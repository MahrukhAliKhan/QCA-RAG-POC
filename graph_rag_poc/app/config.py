"""Load all the environment variables from the .env file """
#Import the necessary libraries
import logging
import os
from functools import lru_cache #Least Recently Used Cache (to cache the results of the function)
from typing import List, Optional
from dotenv import load_dotenv
from neo4j import GraphDatabase #Neo4j Python Driver

#Set up the logger
logger = logging.getLogger(__name__)

#Load the environment variables from the .env file
load_dotenv()

#Define the Azure OpenAI Settings class
class AzureOpenAISettings:
    def __init__(self) -> None:
        self.endpoint: str = os.getenv("AZURE_OPENAI_ENDPOINT", "")
        self.api_key: str = os.getenv("AZURE_OPENAI_API_KEY", "")
        self.api_version: str = os.getenv("AZURE_OPENAI_API_VERSION", "2024-05-01-preview")
        # Chat/completions deployment (GPT-4 or better)
        self.chat_deployment: str = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT", "gpt-4o")
        # Embedding deployment (text-embedding-3-large)
        self.embedding_deployment: str = os.getenv(
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large"
        )

#Define the Azure Search Settings class
class AzureSearchSettings:
    def __init__(self) -> None:
        self.endpoint: str = os.getenv("AZURE_SEARCH_ENDPOINT", "")
        self.api_key: str = os.getenv("AZURE_SEARCH_API_KEY", "")
        self.index_name: str = os.getenv("AZURE_SEARCH_INDEX_NAME", "regulation-chunks")

#Define the Neo4j Settings class
class Neo4jSettings:
    def __init__(self) -> None:
        self.uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user: str = os.getenv("NEO4J_USER", "neo4j")
        self.password: str = os.getenv("NEO4J_PASSWORD", "")

#Define the App Settings class
class AppSettings:
    def __init__(self) -> None:
        self.environment: str = os.getenv("APP_ENV", "development")
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")
        self.azure_openai = AzureOpenAISettings()
        self.azure_search = AzureSearchSettings()
        self.neo4j = Neo4jSettings()

#Define the cached instance of the application settings
@lru_cache()
def get_settings() -> AppSettings:
    """
    Return a cached instance of application settings.
    """
    return AppSettings()


def get_azure_openai_settings() -> AzureOpenAISettings:
    return get_settings().azure_openai


def get_azure_search_settings() -> AzureSearchSettings:
    return get_settings().azure_search


def get_neo4j_settings() -> Neo4jSettings:
    return get_settings().neo4j

#Define the Neo4j Client class
class Neo4jClient:
    """
    Centralized Neo4j client using the official Python driver.
    Use get_neo4j_client() to obtain a shared instance.
    """

    _instance: Optional["Neo4jClient"] = None

    def __init__(self, uri: str, user: str, password: str) -> None:
        if not uri or not user:
            raise ValueError("Neo4j URI and user are required.")
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self._uri = uri
        self._user = user

    def close(self) -> None:
        try:
            self.driver.close()
        except Exception as e:
            logger.warning("Neo4j driver close failed: %s", e)

    def execute(
        self,
        query: str,
        parameters: Optional[dict] = None,
    ) -> List[dict]:
        """
        Run a Cypher query with parameters. Returns list of record dicts.
        """
        params = parameters or {}
        with self.driver.session() as session:
            result = session.run(query, params)
            return [dict(record) for record in result]

    def verify_connectivity(self) -> bool:
        """Check that the database is reachable."""
        try:
            self.driver.verify_connectivity()
            return True
        except Exception as e:
            logger.error("Neo4j connectivity check failed: %s", e)
            return False

#Define the function to get the Neo4j Client
def get_neo4j_client() -> Neo4jClient:
    """
    Return a cached Neo4jClient instance. Caller should not close it
    when using this shared instance (driver is reused for app lifetime).
    """
    if Neo4jClient._instance is None:
        settings = get_neo4j_settings()
        if not settings.password:
            raise ValueError(
                "NEO4J_PASSWORD is not set. Configure Neo4j in environment variables."
            )
        Neo4jClient._instance = Neo4jClient(
            uri=settings.uri,
            user=settings.user,
            password=settings.password,
        )
    return Neo4jClient._instance

