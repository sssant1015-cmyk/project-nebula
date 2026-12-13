"""Basic database and model tests for Project Nebula Phase 1."""

import pytest

from nebula.database import NebulaDatabase
from nebula.models import AlgorithmInfo, Cryptocurrency, DiscoverySource


class TestDatabase:
    """Test database operations."""

    @pytest.fixture(autouse=True)
    def setup_db(self, tmp_path):
        """Set up a fresh database for each test."""
        self.db = NebulaDatabase(str(tmp_path / "test_nebula.db"))
        yield
        self.db.close()

    def test_create_tables(self):
        """Test that tables are created."""
        assert self.db.get_all_coins() == []

    def test_insert_and_get_coin(self):
        """Test inserting and retrieving a coin."""
        coin = Cryptocurrency(
            name="TestCoin",
            ticker="TC",
            website="https://example.com",
            source="test",
        )
        coin_id = self.db.insert_coin(coin)
        assert coin_id > 0

        coins = self.db.get_all_coins()
        assert len(coins) == 1
        assert coins[0]["name"] == "TestCoin"
        assert coins[0]["ticker"] == "TC"

    def test_find_duplicate_by_name(self):
        """Test duplicate detection by name."""
        self.db.insert_coin(Cryptocurrency(
            name="DuplicateCoin", ticker="DC1",
            website="https://example1.com", source="source1",
        ))
        found_by_name = self.db.find_by_name_or_ticker("DuplicateCoin", "")
        assert found_by_name is not None
        assert found_by_name["name"] == "DuplicateCoin"

    def test_find_duplicate_by_ticker(self):
        """Test duplicate detection by ticker."""
        self.db.insert_coin(Cryptocurrency(
            name="CoinX", ticker="XYZ",
            website="https://example.com", source="source1",
        ))
        found = self.db.find_by_name_or_ticker("", "XYZ")
        assert found is not None
        assert found["ticker"] == "XYZ"

    def test_update_coin(self):
        """Test updating a coin."""
        coin = Cryptocurrency(
            name="Updatable", ticker="UA",
            website="https://old.com", source="source1",
        )
        self.db.insert_coin(coin)

        coin.name = "UpdatedName"
        coin.website = "https://new.com"
        assert self.db.update_coin(coin)

        coins = self.db.get_all_coins()
        assert coins[0]["name"] == "UpdatedName"
        assert coins[0]["website"] == "https://new.com"

    def test_algorithm_info(self):
        """Test algorithm information operations."""
        info = AlgorithmInfo(
            name="randomx",
            is_cpu_friendly=True,
            category="Proof-of-Work",
            known_projects=100,
        )
        assert self.db.set_algorithm_info(info)

        retrieved = self.db.get_algorithm_info("randomx")
        assert retrieved is not None
        assert retrieved["is_cpu_friendly"] == 1

    def test_classification_stats(self):
        """Test classification statistics."""
        for i in range(3):
            self.db.insert_coin(Cryptocurrency(
                name=f"Coin{i}", ticker=f"C{i}",
                source="source1", classification="potential_pow",
            ))
        self.db.insert_coin(Cryptocurrency(
            name="Coin4", ticker="C4",
            source="source1", classification="discovered",
        ))

        stats = self.db.get_classification_stats()
        assert stats.get("Potential Proof-of-Work", 0) == 3
        assert stats.get("Discovered", 0) == 1


class TestModels:
    """Test data model operations."""

    def test_cryptocurrency_dataclass(self):
        coin = Cryptocurrency(name="TestCoin", ticker="TC",
                              website="https://example.com", source="test_source")
        assert coin.classification == "unknown"
        coin2 = Cryptocurrency.from_dict(coin.to_dict())
        assert coin2.name == coin.name
        assert coin2.ticker == coin.ticker

    def test_discovery_source_dataclass(self):
        source = DiscoverySource(name="test_source", enabled=True)
        source2 = DiscoverySource.from_dict(source.to_dict())
        assert source2.name == source.name
        assert source2.enabled is True

    def test_algorithm_info_dataclass(self):
        info = AlgorithmInfo(name="randomx", is_cpu_friendly=True, category="Pow")
        info2 = AlgorithmInfo.from_dict(info.to_dict())
        assert info2.name == info.name
        assert info2.is_cpu_friendly is True
