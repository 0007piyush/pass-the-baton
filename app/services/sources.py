# Direct publisher feeds. Availability is checked on each collection.
DEFAULT_SOURCES = [
    ("WIRED AI", "https://www.wired.com/feed/tag/ai/latest/rss", "AI news"),
    ("The Verge", "https://www.theverge.com/rss/index.xml", "Technology news"),
    ("OpenAI", "https://openai.com/news/rss.xml", "AI providers"),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml", "AI providers"),
    ("Hugging Face", "https://huggingface.co/blog/feed.xml", "AI development"),
    ("GitHub Blog", "https://github.blog/feed/", "Developer tools"),
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "AI news"),
    ("Google AI", "https://blog.google/technology/ai/rss/", "AI providers"),
]

TOPIC_KEYWORDS = {
    "Context transfer": ["context transfer", "chat transfer", "chat handoff", "conversation export", "context compression", "context window", "chat history"],
    "Usage limits": ["usage limit", "message limit", "rate limit", "free tier", "free-tier", "message cap"],
    "AI assistants": ["chatgpt", "claude", "gemini", "copilot", "ai assistant", "ai chatbot"],
    "AI productivity": ["ai workflow", "ai coding", "coding assistant", "student ai", "ai agent handoff", "ai agent workflow"],
}
