import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings

load_dotenv(Path(__file__).resolve().parents[2] / "src" / ".env")

embedder = OpenAIEmbeddings(model="text-embedding-3-small", api_key=os.environ["OPENAI_LLM_API_KEY"])


def embed(text):
    """Turn text into a list of numbers that captures its meaning."""
    return embedder.embed_query(text)
