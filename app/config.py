from pydantic_settings import BaseSettings
from typing import Optional, List


class Settings(BaseSettings):
    """应用配置"""
    # 应用基本配置
    APP_NAME: str = "云岫 AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # 数据库配置
    DB_TYPE: str = "sqlserver"  # postgresql or sqlserver
    DB_SERVER: str = ".\\SQL"  # 使用 SQL 实例
    DB_NAME: str = "云岫"
    DB_USER: str = "sa"
    DB_PASSWORD: str = "liruisong1124"
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/mindguard_db"
    DB_CONNECTION_STRING: str = ""
    
    # Redis配置
    REDIS_URL: str = "redis://localhost:6379"
    
    # 安全配置
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # CORS配置
    BACKEND_CORS_ORIGINS: list = ["http://localhost:3000"]
    
    # AI模型配置
    TEXT_MODEL_NAME: str = "bert-base-chinese"
    
    # 安全相关配置
    CRISIS_HOTLINE: str = "400-161-9995"
    
    # 豆包API配置
    DOUBAO_API_KEY: str = ""
    
    # 加密配置
    ENCRYPTION_KEY: str = "RlujWU1OX6jcCMP9pRSaGeIy1tumB2Cu7NNnR0rzZvw="
    
    class Config:
        env_file = ".env"
        case_sensitive = True
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # 构建SQL Server连接字符串
        self.DB_CONNECTION_STRING = (
            f"DRIVER={{ODBC Driver 17 for SQL Server}};"
            f"SERVER={self.DB_SERVER};"
            f"DATABASE={self.DB_NAME};"
            f"UID={self.DB_USER};"
            f"PWD={self.DB_PASSWORD};"
            f"TrustServerCertificate=Yes;"
        )


settings = Settings()
