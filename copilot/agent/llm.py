"""Small helpers that create the Gemini chat and embedding clients."""

from functools import lru_cache

from django.conf import settings
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings


def _require_api_key() -> str:
    api_key = settings.GEMINI_API_KEY
    if not api_key or api_key == "your-gemini-api-key-here":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Add your Gemini API key to .env "
            "(get one at https://aistudio.google.com/apikey)."
        )
    return api_key


@lru_cache(maxsize=1)
def get_chat_model() -> ChatGoogleGenerativeAI:
    """Return a cached Gemini chat model for SQL generation and summarization."""
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=_require_api_key(),
    )


@lru_cache(maxsize=1)
def get_embeddings_model() -> GoogleGenerativeAIEmbeddings:
    """Return a cached Gemini embeddings model matching our pgvector dimension."""
    return GoogleGenerativeAIEmbeddings(
        model=settings.GEMINI_EMBEDDING_MODEL,
        google_api_key=_require_api_key(),
        output_dimensionality=settings.EMBEDDING_DIMENSIONS,
    )
