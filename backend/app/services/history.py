"""
Conversation history storage service.

Persists council conversations to JSON files for browsing and replay.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

from app.logging_config import get_logger

logger = get_logger("history")

# Default storage directory
DATA_DIR = Path(__file__).parent.parent.parent / "data" / "conversations"


@dataclass
class ConversationSummary:
    """Summary of a stored conversation."""
    id: str
    timestamp: str
    prompt: str
    mode: str
    models: list[str]
    synthesis_preview: str
    success: bool


@dataclass
class ConversationRecord:
    """Full conversation record with all details."""
    id: str
    timestamp: str
    prompt: str
    mode: str
    models: list[str]
    sources: list[dict]
    analyzers: list[dict]
    synthesis: dict
    agreements: list[dict]
    disagreements: list[dict]
    warnings: list[str]


class ConversationStore:
    """
    File-based conversation storage.
    
    Each conversation is stored as a separate JSON file.
    """
    
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = data_dir or DATA_DIR
        self.data_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_file_path(self, conversation_id: str) -> Path:
        return self.data_dir / f"{conversation_id}.json"
    
    def save(
        self,
        prompt: str,
        mode: str,
        models: list[str],
        sources: list[dict],
        analyzers: list[dict],
        synthesis: dict,
        agreements: list[dict],
        disagreements: list[dict],
        warnings: list[str],
    ) -> str:
        """
        Save a new conversation.
        
        Returns the conversation ID.
        """
        conversation_id = str(uuid4())[:8]
        timestamp = datetime.utcnow().isoformat() + "Z"
        
        record = ConversationRecord(
            id=conversation_id,
            timestamp=timestamp,
            prompt=prompt,
            mode=mode,
            models=models,
            sources=sources,
            analyzers=analyzers,
            synthesis=synthesis,
            agreements=agreements,
            disagreements=disagreements,
            warnings=warnings,
        )
        
        file_path = self._get_file_path(conversation_id)
        with open(file_path, "w") as f:
            json.dump(asdict(record), f, indent=2)
        
        logger.info("conversation_saved", id=conversation_id, prompt_preview=prompt[:50])
        return conversation_id
    
    def list_conversations(self, limit: int = 50) -> list[ConversationSummary]:
        """List recent conversations, newest first."""
        summaries: list[ConversationSummary] = []
        
        files = sorted(self.data_dir.glob("*.json"), key=os.path.getmtime, reverse=True)
        
        for file_path in files[:limit]:
            try:
                with open(file_path) as f:
                    data = json.load(f)
                
                synthesis_text = data.get("synthesis", {}).get("text", "")
                preview = synthesis_text[:100] + "..." if len(synthesis_text) > 100 else synthesis_text
                
                summaries.append(ConversationSummary(
                    id=data["id"],
                    timestamp=data["timestamp"],
                    prompt=data["prompt"][:200],
                    mode=data["mode"],
                    models=data["models"],
                    synthesis_preview=preview,
                    success=data.get("synthesis", {}).get("ok", False),
                ))
            except Exception as e:
                logger.warning("failed_to_read_conversation", file=str(file_path), error=str(e))
                continue
        
        return summaries
    
    def get(self, conversation_id: str) -> Optional[ConversationRecord]:
        """Get a specific conversation by ID."""
        file_path = self._get_file_path(conversation_id)
        
        if not file_path.exists():
            return None
        
        try:
            with open(file_path) as f:
                data = json.load(f)
            return ConversationRecord(**data)
        except Exception as e:
            logger.error("failed_to_load_conversation", id=conversation_id, error=str(e))
            return None
    
    def delete(self, conversation_id: str) -> bool:
        """Delete a conversation. Returns True if deleted."""
        file_path = self._get_file_path(conversation_id)
        
        if not file_path.exists():
            return False
        
        try:
            file_path.unlink()
            logger.info("conversation_deleted", id=conversation_id)
            return True
        except Exception as e:
            logger.error("failed_to_delete_conversation", id=conversation_id, error=str(e))
            return False


# Global store instance
_store: ConversationStore | None = None


def get_conversation_store() -> ConversationStore:
    """Get or create the global conversation store."""
    global _store
    if _store is None:
        _store = ConversationStore()
    return _store
