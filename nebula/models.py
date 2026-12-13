"""Data models for Project Nebula."""

from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime


@dataclass
class Cryptocurrency:
    """Represents a discovered cryptocurrency project."""
    id: int = 0
    name: str = ""
    ticker: str = ""
    website: str = ""
    github_repo: str = ""
    blockchain_explorer: str = ""
    algorithm: str = ""
    consensus: str = ""
    description: str = ""
    source: str = ""
    discovery_date: str = field(default_factory=lambda: datetime.now().isoformat())
    last_updated: str = field(default_factory=lambda: datetime.now().isoformat())
    classification: str = "unknown"
    is_duplicate: bool = False
    duplicate_of_id: int = 0

    def to_dict(self) -> dict:
        """Convert to dictionary for SQLite storage."""
        return {
            "id": self.id,
            "name": self.name,
            "ticker": self.ticker,
            "website": self.website,
            "github_repo": self.github_repo,
            "blockchain_explorer": self.blockchain_explorer,
            "algorithm": self.algorithm,
            "consensus": self.consensus,
            "description": self.description,
            "source": self.source,
            "discovery_date": self.discovery_date,
            "last_updated": self.last_updated,
            "classification": self.classification,
            "is_duplicate": self.is_duplicate,
            "duplicate_of_id": self.duplicate_of_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Cryptocurrency":
        """Create from dictionary."""
        return cls(
            id=data.get("id", 0),
            name=data.get("name", ""),
            ticker=data.get("ticker", ""),
            website=data.get("website", ""),
            github_repo=data.get("github_repo", ""),
            blockchain_explorer=data.get("blockchain_explorer", ""),
            algorithm=data.get("algorithm", ""),
            consensus=data.get("consensus", ""),
            description=data.get("description", ""),
            source=data.get("source", ""),
            discovery_date=data.get("discovery_date", ""),
            last_updated=data.get("last_updated", ""),
            classification=data.get("classification", "unknown"),
            is_duplicate=data.get("is_duplicate", False),
            duplicate_of_id=data.get("duplicate_of_id", 0),
        )


@dataclass
class DiscoverySource:
    """Represents a cryptocurrency data source."""
    name: str
    base_url: str = ""
    enabled: bool = True
    last_scanned: str = ""
    scan_status: str = "idle"  # idle, scanning, completed, failed
    error_message: str = ""
    coins_discovered: int = 0

    def to_dict(self) -> dict:
        """Convert to dictionary for SQLite storage."""
        return {
            "name": self.name,
            "base_url": self.base_url,
            "enabled": self.enabled,
            "last_scanned": self.last_scanned,
            "scan_status": self.scan_status,
            "error_message": self.error_message,
            "coins_discovered": self.coins_discovered,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DiscoverySource":
        """Create from dictionary."""
        return cls(
            name=data.get("name", ""),
            base_url=data.get("base_url", ""),
            enabled=data.get("enabled", True),
            last_scanned=data.get("last_scanned", ""),
            scan_status=data.get("scan_status", "idle"),
            error_message=data.get("error_message", ""),
            coins_discovered=data.get("coins_discovered", 0),
        )


@dataclass
class AlgorithmInfo:
    """Information about a mining algorithm."""
    name: str
    is_cpu_friendly: bool = False
    category: str = ""
    known_projects: int = 0

    def to_dict(self) -> dict:
        """Convert to dictionary for SQLite storage."""
        return {
            "name": self.name,
            "is_cpu_friendly": 1 if self.is_cpu_friendly else 0,
            "category": self.category,
            "known_projects": self.known_projects,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "AlgorithmInfo":
        """Create from dictionary."""
        return cls(
            name=data.get("name", ""),
            is_cpu_friendly=bool(data.get("is_cpu_friendly", 0)),
            category=data.get("category", ""),
            known_projects=data.get("known_projects", 0),
        )