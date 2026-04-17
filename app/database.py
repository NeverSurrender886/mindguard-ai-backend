"""
异步数据库连接 - 支持PostgreSQL/MySQL/SQL Server
"""
import asyncpg
import pyodbc
from typing import Optional, Any, List, Dict
import asyncio
from concurrent.futures import ThreadPoolExecutor
import redis.asyncio as redis
from .config import settings


class DatabaseManager:
    """强健的异步数据库管理器"""
    
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        self.redis_client = None
        self._executor = ThreadPoolExecutor(max_workers=4)
        self.db_type = "sqlserver"  # 默认
        self._conn_str = settings.DB_CONNECTION_STRING
    
    async def connect(self):
        """建立数据库连接"""
        try:
            if settings.DB_TYPE == "postgresql":
                await self.connect_postgresql(settings.DATABASE_URL)
            else:
                await self.connect_sqlserver(self._conn_str)
            
            # 连接Redis
            try:
                self.redis_client = await redis.from_url(settings.REDIS_URL)
            except Exception as e:
                print(f"Redis连接失败: {e}")
                self.redis_client = None
            print("数据库连接成功")
        except Exception as e:
            print(f"数据库连接失败: {e}")
            # 允许无数据库连接时继续运行
            self.db_type = "none"
            print("应用将以无数据库模式运行")
    
    async def connect_postgresql(self, dsn: str):
        """连接PostgreSQL数据库（异步）"""
        try:
            self.pool = await asyncpg.create_pool(
                dsn,
                min_size=5,
                max_size=20,
                command_timeout=60
            )
            self.db_type = "postgresql"
            print("PostgreSQL连接池创建成功")
        except Exception as e:
            print(f"PostgreSQL连接失败: {e}")
            raise
    
    async def connect_sqlserver(self, conn_str: str):
        """SQL Server通过线程池模拟异步"""
        self._conn_str = conn_str
        self.db_type = "sqlserver"
        # 测试连接
        print(f"尝试连接 SQL Server，连接字符串: {conn_str}")
        loop = asyncio.get_event_loop()
        try:
            await loop.run_in_executor(
                self._executor, 
                lambda: pyodbc.connect(conn_str)
            )
            print("SQL Server连接成功（线程池模式）")
        except Exception as e:
            print(f"SQL Server连接失败: {e}")
            raise
    
    async def disconnect(self):
        """关闭数据库连接"""
        if self.pool:
            await self.pool.close()
        if self.redis_client:
            await self.redis_client.close()
        self._executor.shutdown()
    
    async def execute(self, query: str, *args) -> Any:
        """执行SQL"""
        if self.db_type == "none":
            # 无数据库模式，返回默认值
            return None
        if self.db_type == "postgresql":
            async with self.pool.acquire() as conn:
                return await conn.fetchval(query, *args)
        else:
            # SQL Server通过线程池
            loop = asyncio.get_event_loop()
            def _exec():
                conn = pyodbc.connect(self._conn_str)
                cursor = conn.cursor()
                cursor.execute(query, args)
                conn.commit()
                # 获取ID
                cursor.execute("SELECT @@IDENTITY")
                result = cursor.fetchone()
                conn.close()
                return result[0] if result else None
            return await loop.run_in_executor(self._executor, _exec)
    
    async def fetch(self, query: str, *args) -> List[Dict]:
        """查询数据"""
        if self.db_type == "none":
            # 无数据库模式，返回空列表
            return []
        if self.db_type == "postgresql":
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(query, *args)
                return [dict(row) for row in rows]
        else:
            loop = asyncio.get_event_loop()
            def _fetch():
                conn = pyodbc.connect(self._conn_str)
                cursor = conn.cursor()
                cursor.execute(query, args)
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                rows = cursor.fetchall()
                conn.close()
                return [dict(zip(columns, row)) for row in rows]
            return await loop.run_in_executor(self._executor, _fetch)
    
    async def fetchval(self, query: str, *args) -> Any:
        """获取单个值"""
        if self.db_type == "none":
            # 无数据库模式，返回None
            return None
        if self.db_type == "postgresql":
            async with self.pool.acquire() as conn:
                return await conn.fetchval(query, *args)
        else:
            loop = asyncio.get_event_loop()
            def _fetchval():
                conn = pyodbc.connect(self._conn_str)
                cursor = conn.cursor()
                cursor.execute(query, args)
                row = cursor.fetchone()
                conn.close()
                return row[0] if row else None
            return await loop.run_in_executor(self._executor, _fetchval)


# 创建数据库管理器实例
db_manager = DatabaseManager()
