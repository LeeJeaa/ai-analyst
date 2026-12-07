"""
项目配置管理
"""
from pydantic_settings import BaseSettings
from typing import List, Optional


class Settings(BaseSettings):
    """应用配置"""
    
    # 应用信息
    APP_NAME: str = "新能源汽车AI分析师"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # API配置
    API_PREFIX: str = "/api/v1"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    CORS_METHODS: List[str] = ["GET", "POST", "DELETE", "OPTIONS"]
    CORS_HEADERS: List[str] = ["Authorization", "Content-Type", "Accept", "X-API-Key"]
    REQUIRE_API_KEY: bool = True
    API_KEYS: List[str] = []
    
    # Ollama配置
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    OLLAMA_EMBEDDING_MODEL: str = "bge-large:latest"  # 需要单独拉取
    
    # 数据库配置
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = "new_energy_analyst"
    
    # ChromaDB配置
    CHROMA_PERSIST_DIR: str = "./data/vector/chromadb"
    
    # Neo4j配置
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = ""
    
    # 数据目录
    DATA_DIR: str = "./data"
    STORAGE_DB_PATH: str = "./data/app_state.sqlite3"
    FINANCIAL_DIR: str = "./data/financial"
    RESEARCH_DIR: str = "./data/research"
    MACRO_DIR: str = "./data/macro"
    
    # LangGraph配置
    MAX_ITERATIONS: int = 10
    TIMEOUT_SECONDS: int = 120
    ANALYSIS_WORKER_CONCURRENCY: int = 1
    UPLOAD_PARSE_WORKER_CONCURRENCY: int = 1
    
    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "./logs/app.log"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


# 全局配置实例
settings = Settings()
