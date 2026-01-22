import csv
import datetime
import json
import random
import os
import asyncio
from pathlib import Path
import random
import shutil
import sys
import requests
#3from collections import queue
from queue import Queue
import aiohttp
import aiofiles
from dotenv import load_dotenv
from playwright.async_api import async_playwright
from ollama_test import generate_ai_title
import random
import asyncio
import re

# Add parent directory to sys.path if needed
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv()



class BrowserManager:
    def __init__(self, csv_file="living_room.csv"):
        # Read proxy credentials from environment variables
        self.username = os.getenv("WEBSHARE_USERNAME")
        self.password = os.getenv("WEBSHARE_PASSWORD")
        self.host = os.getenv("WEBSHARE_HOST", "p.webshare.io")
        self.port = int(os.getenv("WEBSHARE_PORT", 80))
        self.csv_file = csv_file
        self.pin_queue = asyncio.Queue()



    def get_proxy_config(self):
        username = self.username
        if not username.endswith("-rotate"):
            username += "-rotate"

        proxy = {
            "server": f"{self.host}:{self.port}",
            "username": username,
            "password": self.password
        }

        print("[DEBUG] Using proxy:", proxy)
        return proxy
    
        
    async def login(self, login_url: str, email: str, password: str):
        proxy = self.get_proxy_config()

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(proxy=proxy)
            context = await browser.new_context()
            page = await context.new_page()

            print(f"[DEBUG] Navigating to {login_url}...")
            await page.goto(login_url, timeout=60000)

            # Example: fill in login form
            print("[DEBUG] Filling login form...")
            await page.fill("#email", email)
            await page.fill("#password", password)

            await page.click("button[type='submit']")
            print("[DEBUG] Submitted login form.")

            # Wait for navigation or confirmation element
            await page.wait_for_load_state("networkidle")
            print("[DEBUG] Login complete.")

            # Optionally, take a screenshot for verification
            #await page.screenshot(path="login_success.png")

            # save cookies + local storage 
            await context.storage_state(path="session.json")
            print("[DEBUG] Session saved to session.json")

            # You can return the context or page to continue work
            return page
        
        """
            Reuses a previously saved browser session to avoid logging in every time.

            How it works:
            1. Loads the saved session state from 'session.json', which includes cookies,
            local storage, and any other relevant browser data.
            2. Opens a new browser context using the saved session.
            3. Navigates to the given `start_url` while maintaining the logged-in state.
            4. Can take a screenshot or return the page/context for further actions.

            Usage:
                - Check if 'session.json' exists before calling this method.
                - If it exists, call `start_with_session(start_url)` to continue working
                with the logged-in session.
                - If it does not exist, call `login()` first to create the session.

            Benefits:
                - Saves time by avoiding repeated logins.
                - Prevents triggering login rate limits or captchas.
                - Useful for bots or automation scripts that run frequently.
    """
    
    async def start_with_session(self, start_url: str):
        proxy = self.get_proxy_config()
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(proxy=proxy)
        context = await browser.new_context(storage_state="session.json")
        page = await context.new_page()

        print("[DEBUG] Starting with saved session...")
        await page.goto(start_url, timeout=60000)
        await page.screenshot(path="session_reuse.png")
        print("[DEBUG] Session reused successfully.")
        
        # DON'T close the browser here
        return browser, page
    

    async def get_browser_page(self, search_url: str):
        if os.path.exists("session.json"):
            print("[INFO] Reusing saved session...")
            browser, page = await self.start_with_session(search_url)
        else:
            print("[INFO] No session found, logging in first...")
            browser, page = await self.login(
                login_url="https://www.pinterest.com/login",
                email=os.getenv("PINTEREST_EMAIL"),
                password=os.getenv("PINTEREST_PASSWORD")
            )
            await page.goto(search_url)
        
        return browser, page
    

    

    async def scrape_image_urls(self, query: str, max_scrolls: int = 10) -> list:
        
        """
        Scrape Pinterest search results for a given query and return a list of image URLs.
        
        Args:
            query (str): Search term for Pinterest.
            max_scrolls (int): Maximum number of scroll iterations.
        
        Returns:
            List[str]: Collected image URLs.
        """

        search_url = f"https://www.pinterest.com/search/pins/?q={query}"
        
        # Step 1: Reuse session or login via get_browser_page
        browser, page = await self.get_browser_page(search_url)
        print(f"[INFO] Browsing Pinterest for query: '{query}'")

        # Step 2: Set up image URL collector
        image_urls = set()

        async def handle_response(response):
            url = response.url
            if "pinimg.com" in url and url.endswith((".jpg", ".png", ".jpeg")):
                image_urls.add(url)

        page.on("response", lambda response: asyncio.create_task(handle_response(response)))

        # Step 3: Scroll and simulate human-like browsing
        for i in range(max_scrolls):
            previous_count = len(image_urls)

            # Random scroll
            random_scroll = random.randint(400, 1200)
            await page.evaluate(f"window.scrollBy(0, {random_scroll})")

            # Random wait
            wait_time = random.uniform(2, 5)
            print(f"[INFO] Scroll {i+1}/{max_scrolls} | Waiting {wait_time:.1f}s...")
            await page.wait_for_timeout(wait_time * 1000)

            # Small random mouse movement
            x = random.randint(100, 800)
            y = random.randint(200, 900)
            await page.mouse.move(x, y, steps=random.randint(3, 7))

            # Stop early if no new images appeared
            if len(image_urls) == previous_count:
                print("[INFO] No new images found — stopping early.")
                break

        # Step 4: Wait a little to ensure all responses are captured
        await page.wait_for_timeout(5000)

        # Step 5: Close browser
        await browser.close()
        print(f"[INFO] ✅ Collected {len(image_urls)} image URLs for '{query}'")

        return list(image_urls)
    
    
    

    async def process_download_queue(self, query: str, max_scrolls: int = 10, download_folder: str = "images", concurrent_downloads: int = 5):
        """
        Scrape Pinterest image URLs and download them concurrently to a folder.

        Args:
            query (str): Pinterest search term.
            max_scrolls (int): Number of scroll iterations in scrape.
            download_folder (str): Folder to save images.
            concurrent_downloads (int): Number of concurrent download workers.
        """
        # Ensure download folder exists
        Path(download_folder).mkdir(parents=True, exist_ok=True)

        # Step 1: Scrape image URLs
        image_urls = await self.scrape_image_urls(query, max_scrolls=max_scrolls)
        print(f"[INFO] Total scraped URLs: {len(image_urls)}")

        # Step 2: Create the input queue and enqueue URLs
        input_queue = asyncio.Queue()
        for url in image_urls:
            await input_queue.put(url)

        # Step 3: Define downloader worker
        async def downloader_worker(worker_id: int):
            async with aiohttp.ClientSession() as session:
                while not input_queue.empty():
                    url = await input_queue.get()
                    try:
                        # Generate a filename based on URL
                        filename = os.path.join(download_folder, os.path.basename(url.split("?")[0]))
                        async with session.get(url) as resp:
                            if resp.status == 200:
                                f = await aiofiles.open(filename, mode="wb")
                                await f.write(await resp.read())
                                await f.close()
                                print(f"[Worker {worker_id}] ✅ Downloaded: {filename}")
                            else:
                                print(f"[Worker {worker_id}] ⚠️ Failed to download {url} (status {resp.status})")
                    except Exception as e:
                        print(f"[Worker {worker_id}] ❌ Error downloading {url}: {e}")
                    finally:
                        input_queue.task_done()

        # Step 4: Start workers concurrently
        workers = [asyncio.create_task(downloader_worker(i+1)) for i in range(concurrent_downloads)]
        await input_queue.join()  # Wait until all downloads complete

        # Cancel remaining worker tasks if any
        for w in workers:
            w.cancel()

        print(f"[INFO] ✅ All images for '{query}' downloaded to {download_folder}")

 

 


    async def generate_metadata(self, image_path: str, link: str) -> dict:
        """
        Generate organic metadata (title, description) for a given image, using a provided link.
        """
        print(f"[INFO] Generating metadata for image: {image_path}")

        # --- Static description ---
        description = "Check out this amazing dog product! Perfect for your furry friend.[Click here](https://google.com)"
        print(f"[INFO] Using static description.")

        # --- AI prompt for a single title ---
        prompt = (
            "You are an expert Pinterest copywriter. "
            "Generate one unique, creative, catchy Pinterest pin title related to dog products. "
            "Do not invent brand names or products that don’t exist. "
            "Keep the title under 50 characters. "
            "Return only the title text on a single line, no JSON or quotes."
        )

        # --- Generate AI title ---
        try:
            title = await generate_ai_title(prompt)
            print(f"[INFO] AI-generated title for pin: {title}")
        except Exception as e:
            print(f"[ERROR] Failed to generate AI title: {e}")
            title = "Dog Product Ideas"

        # --- Return metadata dictionary ---
        metadata = {
            "title": title,          # Clean AI title (value only)
            "description": description,
            "link": link
        }

        print(f"[INFO] Metadata generation complete for {image_path}")
        return metadata




    async def enqueue_pins(self, folder_path: str) -> int:
        """
        Scan the given folder for images and enqueue them for posting.

        Args:
            folder_path (str): Path to the folder containing downloaded images.

        Returns:
            int: Total number of pins enqueued.
        """
        # Ensure folder exists
        if not os.path.exists(folder_path):
            raise FileNotFoundError(f"Folder not found: {folder_path}")

        total = 0

        # Iterate through all files in folder
        for filename in os.listdir(folder_path):
            if filename.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                image_data = {
                    "path": os.path.join(folder_path, filename),
                    "topic": os.path.basename(folder_path),
                    "title": filename.replace("_", " ").split(".")[0].title()
                }
                await self.pin_queue.put(image_data)
                total += 1
                break

        print(f"[+] Enqueued {total} images from '{folder_path}'.")
        return total
    



    async def simulate_human_behavior(self, page):
        """
        Simulate human-like browsing behavior on the page.
        """
        # Random small scroll
        scroll_amount = random.randint(100, 600)
        await page.evaluate(f"window.scrollBy(0, {scroll_amount})")
        
        # Random mouse movement
        x = random.randint(100, 800)
        y = random.randint(100, 600)
        await page.mouse.move(x, y, steps=random.randint(2, 5))
        
        # Random delay
        await asyncio.sleep(random.uniform(1.5, 3.5))



    async def create_pin(self, image_path: str, pin_data: dict):
        """
        Create a Pinterest pin on the new /pin-creation-tool/ page.
        Ensures image upload before filling title/description and clicking Publish.
        """
        browser, page = await self.get_browser_page("https://www.pinterest.com/pin-creation-tool/")

        try:
            # === 1️⃣ Generate or merge metadata
            link_for_pin = pin_data.get("link") or "https://example.com"  # pass the link
            generated = await self.generate_metadata(image_path, link=link_for_pin)

            # Use AI-generated metadata directly
            metadata = {
                "title": generated["title"],            # ALWAYS use AI title
                "description": generated["description"],# AI title and static description
                "link": generated["link"],              # link from generate_metadata
            }



            await self.simulate_human_behavior(page)

            # === 2️⃣ Upload image first
            file_input = page.locator('input#storyboard-upload-input[type="file"]')
            await file_input.wait_for(timeout=60000)
            await file_input.set_input_files(image_path)
            print(f"[DEBUG] ✅ Image uploaded: {image_path}")

            # Wait for Pinterest to process the image
            await asyncio.sleep(random.uniform(4, 7))

            # === 3️⃣ Fill title
            title_input = page.locator('input#storyboard-selector-title')
            await title_input.wait_for(timeout=60000)
            await title_input.fill(metadata["title"])
            print(f"[DEBUG] 📝 Title filled: {metadata['title']}")

            # fill the link
            link_input = page.locator('#WebsiteField')
            await link_input.wait_for(timeout=10000)
            await link_input.fill(metadata["link"])
            print(f"[DEBUG] 📝 Link filled: {metadata['link']}")

            await asyncio.sleep(random.uniform(1, 3))

            # === 4️⃣ Fill description (Draft.js editor)
            # Wait for the inner editable div to be ready
            await page.wait_for_function(
                """
                () => {
                    const outer = document.querySelector('div[aria-label="Add a detailed description"]');
                    return outer && outer.querySelector('div[data-contents="true"] br[data-text="true"]');
                }
                """,
                timeout=20000
            )

            # Locate the inner Draft.js editor
            description_editor = page.locator(
                'div[aria-label="Add a detailed description"] div[data-contents="true"]'
            )

            # Ensure it's visible
            await description_editor.wait_for(state="visible", timeout=10000)

            # Focus and fill the text
            await description_editor.click(force=True)
            await description_editor.fill(metadata["description"])
            print(f"[DEBUG] 📝 Description filled: {metadata['description'][:60]}...")

            await asyncio.sleep(random.uniform(1, 2))

            # === 5️⃣ Publish button
            publish_btn = page.locator('button:has(div.dgb.tg7.fxm.wm0:has-text("Publish"))').first

            await publish_btn.wait_for(timeout=60000)
            await page.wait_for_function(
                """el => el && !el.disabled && el.offsetParent !== null""",
                arg=await publish_btn.element_handle(),
                timeout=30000
            )

            await publish_btn.click()
            print(f"[INFO] 🚀 Clicked Publish for {image_path}")

            await asyncio.sleep(random.uniform(5, 8))
            print(f"[SUCCESS] ✅ Pin successfully posted: {image_path}")
            return True

        except Exception as e:
            print(f"[ERROR] ❌ Failed to post pin {image_path}: {e}")
            return False

        finally:
            await browser.close()

    def cleanup_after_pin(self, image_path):
        if os.path.exists(image_path):
            os.remove(image_path)
            print(f"[CLEANUP] Deleted {image_path}")




    async def process_pin_queue(self, folder_path: str, concurrent_posts: int = 1):
        total_pins = await self.enqueue_pins(folder_path)
        if total_pins == 0:
            print("[WARN] No pins to process.")
            return
        

        async def pin_worker(worker_id: int):
            while not self.pin_queue.empty():
                pin_data = await self.pin_queue.get()
                try:
                    success = await self.create_pin(pin_data["path"], pin_data)
                    if success:
                        self.cleanup_after_pin(pin_data["path"])
                    await asyncio.sleep(random.uniform(30, 90))  # human-like interval
                except Exception as e:
                    print(f"[Worker {worker_id}] ❌ Error: {e}")
                finally:
                    self.pin_queue.task_done()

        workers = [asyncio.create_task(pin_worker(i+1)) for i in range(concurrent_posts)]
        await self.pin_queue.join()
        for w in workers:
            w.cancel()
        print("[INFO] ✅ All pins processed.")
    

if __name__ == "__main__":

    async def function_2():
        folder_path = "images"  # folder containing downloaded images
        manager = BrowserManager()
        await manager.process_pin_queue(folder_path, concurrent_posts=1)  # ✅ just await


    asyncio.run(function_2())





    