import subprocess
import asyncio
import re
import random

def sanitize_title(title: str) -> str:
    """
    Safely clean AI-generated titles:
    - Remove leading phrases like 'Sure, here is...'
    - Remove leading/trailing whitespace
    - Remove leading numbering like '1.', '2)' etc.
    - Remove leading/trailing quotes, brackets, braces, bullets, markdown asterisks
    - Collapse multiple spaces
    """
    if not title:
        return None

    title = title.strip()

    # Remove common AI prefixes (everything before a colon or newline)
    title = re.sub(r'^(Sure, here is .*?:\s*|Here is .*?:\s*|Title:?\s*)', '', title, flags=re.IGNORECASE)

    # Remove markdown bold/italic asterisks
    title = title.strip('*')

    # Remove leading numbering (1., 2), 3-) etc.)
    title = re.sub(r'^\d+[\.\)\-]\s*', '', title)

    # Remove leading/trailing quotes
    title = re.sub(r'^["\']+', '', title)
    title = re.sub(r'["\']+$', '', title)

    # Remove leading/trailing brackets, braces, bullets
    title = re.sub(r'^[\[\]\{\}・\-\*]+', '', title)
    title = re.sub(r'[\[\]\{\}・\-\*]+$', '', title)

    # Collapse multiple spaces
    title = re.sub(r'\s+', ' ', title)

    # Skip lines that are empty or only symbols
    if not title or re.fullmatch(r'[\[\]\{\}]+', title):
        return None

    return title


async def generate_ai_title(prompt: str, model: str = "gemma:2b") -> str:
    """
    Generate one AI-driven Pinterest title.
    Returns a clean string, ready to use as a pin title.
    """
    try:
        result = await asyncio.to_thread(
            subprocess.run,
            ["ollama", "run", model],
            input=prompt.encode("utf-8"),
            capture_output=True,
            timeout=60
        )

        output = result.stdout.decode("utf-8").strip()
        print(f"[DEBUG] Raw AI output:\n{output}")

        # Split by lines, sanitize, and return first usable one
        for line in output.splitlines():
            clean_line = sanitize_title(line)
            if clean_line:
                print(f"[INFO] Selected AI title: {clean_line}")
                return clean_line

        # Fallback if no usable line
        return "Dog Product Ideas"

    except Exception as e:
        print(f"[ERROR] Failed to generate AI title: {e}")
        return "Dog Product Ideas"


# -----------------------------
# Test block
# -----------------------------
if __name__ == "__main__":
    async def main():
        prompt = (
            "You are an expert Pinterest copywriter. "
            "Generate 5 unique, creative, catchy Pinterest pin titles related to dog products. "
            "Do not invent brand names or products that don’t exist. "
            "Keep titles under 50 characters. "
            "Return one title per line."
        )

        title = await generate_ai_title(prompt, model="gemma:2b")
        print(f"\nGenerated Title:\n{title}")

    asyncio.run(main())
