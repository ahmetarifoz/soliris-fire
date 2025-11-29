"""SQLite database for configuration management."""
import sqlite3
import json
import threading
from typing import Any, Dict, Optional, List
from loguru import logger


class ConfigDatabase:
    """Thread-safe SQLite database for configuration management."""
    
    def __init__(self, db_path: str = "config.db"):
        self.db_path = db_path
        self._local = threading.local()
        self._init_db()
    
    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn'):
            self._local.conn = sqlite3.connect(self.db_path, check_same_thread=False)
            self._local.conn.row_factory = sqlite3.Row
        return self._local.conn
    
    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # Configuration table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                value_type TEXT NOT NULL,
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(section, key)
            )
        """)
        
        # Configuration history
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS config_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL,
                key TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                changed_by TEXT,
                changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Detection events log
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS detection_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id TEXT NOT NULL,
                label TEXT NOT NULL,
                confidence REAL NOT NULL,
                bbox TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # System metrics
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS system_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_name TEXT NOT NULL,
                metric_value REAL NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        logger.info(f"Database initialized: {self.db_path}")
    
    def set_config(self, section: str, key: str, value: Any, 
                   value_type: str = "string", description: str = "",
                   changed_by: str = "system") -> bool:
        """Set configuration value."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # Get old value for history
        cursor.execute(
            "SELECT value FROM config WHERE section = ? AND key = ?",
            (section, key)
        )
        row = cursor.fetchone()
        old_value = row[0] if row else None
        
        # Convert value to JSON string
        value_str = json.dumps(value)
        
        # Update or insert config
        cursor.execute("""
            INSERT INTO config (section, key, value, value_type, description, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(section, key) DO UPDATE SET
                value = excluded.value,
                value_type = excluded.value_type,
                description = excluded.description,
                updated_at = CURRENT_TIMESTAMP
        """, (section, key, value_str, value_type, description))
        
        # Add to history
        cursor.execute("""
            INSERT INTO config_history (section, key, old_value, new_value, changed_by)
            VALUES (?, ?, ?, ?, ?)
        """, (section, key, old_value, value_str, changed_by))
        
        conn.commit()
        logger.info(f"Config updated: {section}.{key} = {value}")
        return True
    
    def get_config(self, section: str, key: str, default: Any = None) -> Any:
        """Get configuration value."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT value, value_type FROM config WHERE section = ? AND key = ?",
            (section, key)
        )
        row = cursor.fetchone()
        
        if row is None:
            return default
        
        try:
            return json.loads(row[0])
        except json.JSONDecodeError:
            return row[0]
    
    def get_section(self, section: str) -> Dict[str, Any]:
        """Get all configuration values in a section."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute(
            "SELECT key, value FROM config WHERE section = ?",
            (section,)
        )
        
        result = {}
        for row in cursor.fetchall():
            try:
                result[row[0]] = json.loads(row[1])
            except json.JSONDecodeError:
                result[row[0]] = row[1]
        
        return result
    
    def get_all_config(self) -> Dict[str, Dict[str, Any]]:
        """Get all configuration values grouped by section."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT section, key, value FROM config")
        
        result = {}
        for row in cursor.fetchall():
            section = row[0]
            key = row[1]
            
            if section not in result:
                result[section] = {}
            
            try:
                result[section][key] = json.loads(row[2])
            except json.JSONDecodeError:
                result[section][key] = row[2]
        
        return result
    
    def delete_config(self, section: str, key: str, changed_by: str = "system") -> bool:
        """Delete configuration value."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        # Get old value for history
        cursor.execute(
            "SELECT value FROM config WHERE section = ? AND key = ?",
            (section, key)
        )
        row = cursor.fetchone()
        old_value = row[0] if row else None
        
        # Delete config
        cursor.execute(
            "DELETE FROM config WHERE section = ? AND key = ?",
            (section, key)
        )
        
        # Add to history
        if old_value:
            cursor.execute("""
                INSERT INTO config_history (section, key, old_value, new_value, changed_by)
                VALUES (?, ?, ?, NULL, ?)
            """, (section, key, old_value, changed_by))
        
        conn.commit()
        logger.info(f"Config deleted: {section}.{key}")
        return cursor.rowcount > 0
    
    def get_config_history(self, section: Optional[str] = None, 
                          key: Optional[str] = None, 
                          limit: int = 100) -> List[Dict[str, Any]]:
        """Get configuration change history."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = "SELECT * FROM config_history WHERE 1=1"
        params = []
        
        if section:
            query += " AND section = ?"
            params.append(section)
        
        if key:
            query += " AND key = ?"
            params.append(key)
        
        query += " ORDER BY changed_at DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        
        return [dict(row) for row in cursor.fetchall()]
    
    def log_detection(self, camera_id: str, label: str, confidence: float, bbox: List[float]):
        """Log detection event."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        bbox_str = json.dumps(bbox)
        cursor.execute("""
            INSERT INTO detection_events (camera_id, label, confidence, bbox)
            VALUES (?, ?, ?, ?)
        """, (camera_id, label, confidence, bbox_str))
        
        conn.commit()
    
    def get_detection_events(self, camera_id: Optional[str] = None,
                            label: Optional[str] = None,
                            limit: int = 100) -> List[Dict[str, Any]]:
        """Get detection events."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = "SELECT * FROM detection_events WHERE 1=1"
        params = []
        
        if camera_id:
            query += " AND camera_id = ?"
            params.append(camera_id)
        
        if label:
            query += " AND label = ?"
            params.append(label)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        
        events = []
        for row in cursor.fetchall():
            event = dict(row)
            try:
                event['bbox'] = json.loads(event['bbox'])
            except json.JSONDecodeError:
                pass
            events.append(event)
        
        return events
    
    def log_metric(self, metric_name: str, metric_value: float):
        """Log system metric."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO system_metrics (metric_name, metric_value)
            VALUES (?, ?)
        """, (metric_name, metric_value))
        
        conn.commit()
    
    def get_metrics(self, metric_name: Optional[str] = None,
                   limit: int = 100) -> List[Dict[str, Any]]:
        """Get system metrics."""
        conn = self._get_connection()
        cursor = conn.cursor()
        
        query = "SELECT * FROM system_metrics WHERE 1=1"
        params = []
        
        if metric_name:
            query += " AND metric_name = ?"
            params.append(metric_name)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        cursor.execute(query, params)
        
        return [dict(row) for row in cursor.fetchall()]
    
    def initialize_from_yaml(self, config_dict: Dict[str, Any]):
        """Initialize database from YAML config."""
        for section, values in config_dict.items():
            if isinstance(values, dict):
                for key, value in values.items():
                    value_type = type(value).__name__
                    self.set_config(section, key, value, value_type, 
                                  changed_by="yaml_init")
        
        logger.info("Database initialized from YAML config")
    
    def close(self):
        """Close database connection."""
        if hasattr(self._local, 'conn'):
            self._local.conn.close()
            delattr(self._local, 'conn')


# Global database instance
db = ConfigDatabase()
