#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
三分钟热情项目管理系统 - MySQL数据库版本（重构版）
使用统一的projects表替代原来的三个表（incubator、active_experiments、archive）
通过status字段区分：'concept'（概念）、'active'（实验）、'archived'（存档）
"""

import logging
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from decimal import Decimal

logger = logging.getLogger(__name__)

try:
    import pymysql
    MYSQL_AVAILABLE = True
except ImportError:
    MYSQL_AVAILABLE = False
    logger.warning("PyMySQL未安装，无法使用MySQL存储")


class ProjectManagerMySQL:
    """项目管理核心类 - MySQL数据库版本（使用统一projects表）"""
    
    def __init__(self, host: str, port: int, user: str, password: str, database: str = 'threemins'):
        if not MYSQL_AVAILABLE:
            raise RuntimeError("PyMySQL未安装，请安装: pip install pymysql")
        
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        
        # 测试连接
        self._test_connection()
        self._ensure_product_fields()
        self._ensure_business_tables()
        self._ensure_life_coach_tables()

    def _ensure_product_fields(self):
        """为已运行的旧数据库补齐新版字段，不改动现有数据。"""
        required_columns = {
            'next_action': "TEXT COMMENT '下一步最小行动'",
            'last_progress_at': "DATETIME NULL COMMENT '最后一次推进时间'",
            'wake_at': "DATE NULL COMMENT '暂停后重新唤醒日期'",
            'outcome': "VARCHAR(30) NULL COMMENT '结束类型'",
            'conclusion': "TEXT COMMENT '探索结论'",
        }
        rows = self._execute_query(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'projects'",
            (self.database,)
        )
        existing = {row['COLUMN_NAME'] for row in rows}
        for column, definition in required_columns.items():
            if column not in existing:
                self._execute_query(
                    f"ALTER TABLE projects ADD COLUMN `{column}` {definition}",
                    fetch=False
                )

    def _ensure_business_tables(self):
        """创建独立的90天商业验证数据表，不影响原有项目数据。"""
        statements = [
            """CREATE TABLE IF NOT EXISTS business_experiments (
                id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200) NOT NULL,
                customer VARCHAR(300) NOT NULL, pain TEXT NOT NULL, offer_text TEXT NOT NULL,
                price DECIMAL(10,2) NOT NULL DEFAULT 0, target_customers INT NOT NULL DEFAULT 10,
                target_revenue DECIMAL(12,2) NOT NULL DEFAULT 5000, start_date DATE NOT NULL,
                end_date DATE NOT NULL, status VARCHAR(20) NOT NULL DEFAULT 'active',
                decision VARCHAR(20) NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
                INDEX idx_business_status (status)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS business_checkins (
                id INT AUTO_INCREMENT PRIMARY KEY, experiment_id INT NOT NULL, checkin_date DATE NOT NULL,
                contacts INT NOT NULL DEFAULT 0, interviews INT NOT NULL DEFAULT 0,
                offers INT NOT NULL DEFAULT 0, paid_customers INT NOT NULL DEFAULT 0,
                revenue DECIMAL(12,2) NOT NULL DEFAULT 0, evidence TEXT, next_action TEXT,
                created_at DATETIME NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES business_experiments(id) ON DELETE CASCADE,
                INDEX idx_checkin_experiment_date (experiment_id, checkin_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS business_reviews (
                id INT AUTO_INCREMENT PRIMARY KEY, experiment_id INT NOT NULL, review_date DATE NOT NULL,
                repeated_pain TEXT, customer_behavior TEXT, biggest_risk TEXT, next_test TEXT NOT NULL,
                decision VARCHAR(20) NOT NULL, created_at DATETIME NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES business_experiments(id) ON DELETE CASCADE,
                INDEX idx_review_experiment_date (experiment_id, review_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
        ]
        for sql in statements:
            self._execute_query(sql, fetch=False)

    def _ensure_life_coach_tables(self):
        """创建行动教练数据表（周期目标 + 不定时验收记录 + 日历候选）。"""
        statements = [
            """CREATE TABLE IF NOT EXISTS life_actions (
                id INT AUTO_INCREMENT PRIMARY KEY, action_date DATE NOT NULL,
                category VARCHAR(32) NOT NULL, title VARCHAR(300) NOT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'planned', result_note TEXT,
                business_experiment_id INT NULL, business_checkin_id INT NULL,
                created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
                UNIQUE KEY uq_life_action_date_category (action_date, category),
                INDEX idx_life_action_date (action_date),
                FOREIGN KEY (business_experiment_id) REFERENCES business_experiments(id) ON DELETE SET NULL,
                FOREIGN KEY (business_checkin_id) REFERENCES business_checkins(id) ON DELETE SET NULL
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS daily_reviews (
                id INT AUTO_INCREMENT PRIMARY KEY, review_date DATE NOT NULL,
                location_scope VARCHAR(30) NOT NULL, low_stimulation_bucket VARCHAR(20) NOT NULL,
                day_note TEXT, completed_at DATETIME NOT NULL, created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL, UNIQUE KEY uq_daily_review_date (review_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS calendar_observations (
                id INT AUTO_INCREMENT PRIMARY KEY, source_event_id VARCHAR(255) NOT NULL,
                event_date DATE NOT NULL, starts_at VARCHAR(40) NULL, ends_at VARCHAR(40) NULL,
                category VARCHAR(32) NULL, title VARCHAR(300) NULL, received_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL, UNIQUE KEY uq_calendar_source_event (source_event_id),
                INDEX idx_calendar_event_date (event_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS life_periods (
                id INT AUTO_INCREMENT PRIMARY KEY, start_date DATE NOT NULL, end_date DATE NOT NULL,
                world_target INT NOT NULL DEFAULT 0, relationship_target INT NOT NULL DEFAULT 0,
                business_external_target INT NOT NULL DEFAULT 0, status VARCHAR(20) NOT NULL DEFAULT 'active',
                note TEXT, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL,
                INDEX idx_life_period_status (status),
                INDEX idx_life_period_dates (start_date, end_date)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
            """CREATE TABLE IF NOT EXISTS life_action_records (
                id INT AUTO_INCREMENT PRIMARY KEY, period_id INT NOT NULL,
                category VARCHAR(32) NOT NULL, title VARCHAR(300) NOT NULL,
                source VARCHAR(20) NOT NULL DEFAULT 'manual',
                calendar_observation_id INT NULL, note TEXT, business_checkin_id INT NULL,
                completed_at DATETIME NOT NULL, created_at DATETIME NOT NULL,
                FOREIGN KEY (period_id) REFERENCES life_periods(id) ON DELETE CASCADE,
                INDEX idx_life_record_period (period_id),
                INDEX idx_life_record_category (category)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"""
        ]
        for sql in statements:
            self._execute_query(sql, fetch=False)
        self._ensure_calendar_acknowledged_column()

    def _ensure_calendar_acknowledged_column(self):
        """为日历观察补上“已确认为完成”标记列（幂等）。"""
        rows = self._execute_query(
            "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=%s "
            "AND TABLE_NAME='calendar_observations' AND COLUMN_NAME='acknowledged_at'",
            (self.database,)
        )
        if not rows:
            self._execute_query(
                "ALTER TABLE calendar_observations ADD COLUMN acknowledged_at DATETIME NULL",
                fetch=False
            )
    
    def _get_connection(self):
        """获取数据库连接"""
        return pymysql.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=self.database,
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False
        )
    
    def _test_connection(self):
        """测试数据库连接"""
        try:
            conn = self._get_connection()
            conn.close()
            logger.info("MySQL数据库连接成功")
        except Exception as e:
            logger.error(f"MySQL数据库连接失败: {e}")
            raise
    
    def _execute_query(self, sql: str, params: tuple = None, fetch: bool = True):
        """执行SQL查询"""
        conn = None
        try:
            conn = self._get_connection()
            with conn.cursor() as cursor:
                if params:
                    cursor.execute(sql, params)
                else:
                    cursor.execute(sql)
                if fetch:
                    result = cursor.fetchall()
                    conn.commit()
                    return result
                else:
                    conn.commit()
                    return cursor.lastrowid
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"SQL执行失败: {sql}, 参数: {params}, 错误: {e}")
            import traceback
            logger.error(traceback.format_exc())
            raise
        finally:
            if conn:
                conn.close()
    
    # ========== 兴趣孵化池操作 ==========
    
    def add_to_incubator(self, idea: str, notes: str = ""):
        """添加想法到兴趣孵化池"""
        now = datetime.now()
        sql = """
            INSERT INTO projects (idea, notes, status, created_at, updated_at)
            VALUES (%s, %s, 'concept', %s, %s)
        """
        idea_id = self._execute_query(
            sql,
            (idea, notes, now, now),
            fetch=False
        )
        logger.info(f"成功添加想法到孵化池，ID: {idea_id}")
        return idea_id
    
    def remove_from_incubator(self, idea_id: int):
        """从兴趣孵化池移除想法"""
        sql = "DELETE FROM projects WHERE id = %s AND status = 'concept'"
        self._execute_query(sql, (idea_id,), fetch=False)
        logger.info(f"成功移除想法 ID: {idea_id}")
    
    def _load_json(self, table_name_or_path, page: int = None, per_page: int = None) -> List:
        """从数据库表加载数据（兼容原有接口）
        
        Args:
            table_name_or_path: 表名或路径
            page: 页码（从1开始），如果为None则返回所有数据
            per_page: 每页数量，如果为None则返回所有数据
        
        Returns:
            如果指定了分页参数，返回字典 {'items': [...], 'total': 总数, 'page': 页码, 'per_page': 每页数量, 'pages': 总页数}
            否则返回列表（兼容旧接口）
        """
        # 兼容原有接口：可能传入文件路径，需要转换为状态
        if isinstance(table_name_or_path, str):
            if 'incubator' in table_name_or_path:
                status = 'concept'
            elif 'active_experiments' in table_name_or_path:
                status = 'active'
            elif 'archive' in table_name_or_path:
                status = 'archived'
            else:
                # 如果直接传入状态值
                status = table_name_or_path if table_name_or_path in ['concept', 'active', 'paused', 'archived'] else None
        else:
            status = table_name_or_path if table_name_or_path in ['concept', 'active', 'paused', 'archived'] else None
        
        if status is None:
            return [] if page is None else {'items': [], 'total': 0, 'page': 1, 'per_page': per_page or 10, 'pages': 0}
        
        # 先查询总数
        count_sql = "SELECT COUNT(*) as total FROM projects WHERE status = %s"
        total_result = self._execute_query(count_sql, (status,))
        total = total_result[0]['total'] if total_result else 0
        
        # 根据状态查询projects表
        if status == 'concept':
            base_sql = """
                SELECT * FROM projects 
                WHERE status = 'concept' 
                ORDER BY created_at DESC
            """
        elif status == 'active':
            base_sql = """
                SELECT * FROM projects 
                WHERE status = 'active' 
                ORDER BY created_at DESC
            """
        elif status == 'paused':
            base_sql = """
                SELECT * FROM projects
                WHERE status = 'paused'
                ORDER BY wake_at ASC, updated_at DESC
            """
        elif status == 'archived':
            base_sql = """
                SELECT * FROM projects 
                WHERE status = 'archived' 
                ORDER BY completed_at DESC, created_at DESC
            """
        else:
            return [] if page is None else {'items': [], 'total': 0, 'page': 1, 'per_page': per_page or 10, 'pages': 0}
        
        # 如果指定了分页参数，添加LIMIT和OFFSET
        if page is not None and per_page is not None:
            offset = (page - 1) * per_page
            sql = f"{base_sql} LIMIT {per_page} OFFSET {offset}"
        else:
            sql = base_sql
        
        rows = self._execute_query(sql)
        logger.info(f"从projects表查询到 {len(rows)} 条状态为 '{status}' 的记录（总数: {total}）")
        
        # 转换为JSON格式（兼容原有格式）
        result = []
        for row in rows:
            item = dict(row)
            project_id = item['id']
            
            item['progress_notes'] = []
            # 列表页面不展示进度，分页时跳过逐项目查询。
            if page is None:
                progress_rows = self._execute_query("""
                    SELECT created_at, note FROM progress_notes
                    WHERE project_id = %s ORDER BY created_at ASC
                """, (project_id,))
                for p_row in progress_rows:
                    created_at = p_row['created_at']
                    date_str = created_at.strftime('%Y-%m-%d %H:%M:%S') if isinstance(created_at, datetime) else str(created_at)
                    item['progress_notes'].append({'date': date_str, 'note': p_row['note']})
            
            # 转换Decimal类型为float（用于JSON序列化）
            for key, value in item.items():
                if isinstance(value, Decimal):
                    item[key] = float(value)
            
            # 转换日期格式为字符串
            for key in ['created_at', 'updated_at', 'completed_at', 'start_date', 'end_date']:
                if key in item and item[key]:
                    if isinstance(item[key], datetime):
                        if key in ['start_date', 'end_date']:
                            item[key] = item[key].strftime('%Y-%m-%d')
                        else:
                            item[key] = item[key].strftime('%Y-%m-%d %H:%M:%S')
                    elif hasattr(item[key], 'strftime'):
                        # date对象
                        if key in ['start_date', 'end_date']:
                            item[key] = item[key].strftime('%Y-%m-%d')
                        else:
                            item[key] = item[key].strftime('%Y-%m-%d %H:%M:%S')
                    elif isinstance(item[key], str):
                        # 已经是字符串格式，确保格式正确
                        if key in ['start_date', 'end_date'] and len(item[key]) > 10:
                            try:
                                dt = datetime.strptime(item[key], '%Y-%m-%d %H:%M:%S')
                                item[key] = dt.strftime('%Y-%m-%d')
                            except:
                                pass
            
            result.append(item)
        
        # 如果指定了分页参数，返回分页结果
        if page is not None and per_page is not None:
            pages = (total + per_page - 1) // per_page if per_page > 0 else 0
            return {
                'items': result,
                'total': total,
                'page': page,
                'per_page': per_page,
                'pages': pages
            }
        
        return result
    
    def _save_json(self, table_name_or_path, data: List):
        """保存数据到数据库（兼容原有接口）"""
        # MySQL版本中，数据通过具体方法直接写入数据库
        # 此方法主要用于兼容原有接口，实际不会被调用
        pass
    
    # 兼容原有接口：提供文件路径属性
    @property
    def incubator_file(self):
        return 'incubator'
    
    @property
    def active_file(self):
        return 'active_experiments'
    
    @property
    def archive_file(self):
        return 'archive'
    
    def get_project_detail(self, project_id: int):
        """按 id 读取项目详情（任意状态）+ 其所有进度记录，用于详情页展示。

        返回 dict；未找到返回 None。字段中 Decimal 转 float，日期转字符串。
        """
        rows = self._execute_query(
            "SELECT * FROM projects WHERE id = %s",
            (project_id,),
        )
        if not rows:
            return None
        item = dict(rows[0])

        # 进度记录（反馈进展历史）
        item['progress_notes'] = []
        progress_rows = self._execute_query(
            "SELECT created_at, note FROM progress_notes "
            "WHERE project_id = %s ORDER BY created_at ASC",
            (project_id,),
        )
        for p_row in progress_rows:
            created_at = p_row['created_at']
            date_str = (created_at.strftime('%Y-%m-%d %H:%M:%S')
                        if isinstance(created_at, datetime) else str(created_at))
            item['progress_notes'].append({'date': date_str, 'note': p_row['note']})

        # Decimal 转 float
        for key, value in list(item.items()):
            if isinstance(value, Decimal):
                item[key] = float(value)
        # 日期转字符串
        for key in ['created_at', 'updated_at', 'completed_at', 'start_date', 'end_date']:
            if key in item and item[key]:
                v = item[key]
                if isinstance(v, datetime):
                    item[key] = v.strftime('%Y-%m-%d') if key in ('start_date', 'end_date') else v.strftime('%Y-%m-%d %H:%M:%S')
                elif hasattr(v, 'strftime'):
                    item[key] = v.strftime('%Y-%m-%d') if key in ('start_date', 'end_date') else v.strftime('%Y-%m-%d %H:%M:%S')
        return item

    # ========== 进行中实验操作 ==========
    
    def start_experiment(self, idea_id: Optional[int] = None, 
                        idea_text: str = "", 
                        goal: str = "", 
                        budget: float = 0.0,
                        duration_days: int = 7,
                        next_action: str = ""):
        """从孵化池启动实验，或直接创建新实验"""
        active_count = self._execute_query(
            "SELECT COUNT(*) AS total FROM projects WHERE status = 'active'"
        )[0]['total']
        if active_count >= 3:
            raise ValueError('同时最多进行 3 个实验，请先暂停或结束一个')
        now = datetime.now()
        start_date = now
        end_date = start_date + timedelta(days=duration_days)
        
        # 如果提供了idea_id，从孵化池获取信息并更新状态
        if idea_id:
            sql = "SELECT idea, notes FROM projects WHERE id = %s AND status = 'concept'"
            result = self._execute_query(sql, (idea_id,))
            if not result:
                raise ValueError(f"未找到ID为 {idea_id} 的概念想法")
            
            idea_text = result[0]['idea']
            notes = result[0].get('notes', '')  # 保留notes字段
            # 更新状态从 'concept' 到 'active'，保留notes字段
            sql = """
                UPDATE projects 
                SET idea = %s, notes = %s, goal = %s, budget = %s, start_date = %s, end_date = %s,
                    duration_days = %s, next_action = %s, status = 'active', updated_at = %s
                WHERE id = %s
            """
            self._execute_query(
                sql,
                (idea_text, notes, goal, budget, start_date.date(), end_date.date(),
                 duration_days, next_action, now, idea_id),
                fetch=False
            )
            exp_id = idea_id
            logger.info(f"成功将概念 {idea_id} 转换为实验")
        else:
            # 直接创建新实验
            sql = """
                INSERT INTO projects 
                (idea, goal, budget, start_date, end_date, duration_days, next_action, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'active', %s, %s)
            """
            exp_id = self._execute_query(
                sql,
                (idea_text, goal, budget, start_date.date(), end_date.date(),
                 duration_days, next_action, now, now),
                fetch=False
            )
            logger.info(f"成功创建新实验，ID: {exp_id}")
        
        return exp_id
    
    def add_progress_note(self, experiment_id: int, note: str, next_action: str = ""):
        """为实验添加进度记录"""
        # 检查实验是否存在且状态为active
        sql = "SELECT id FROM projects WHERE id = %s AND status = 'active'"
        result = self._execute_query(sql, (experiment_id,))
        if not result:
            raise ValueError(f"未找到ID为 {experiment_id} 的进行中实验")
        
        sql = """
            INSERT INTO progress_notes (project_id, note, created_at)
            VALUES (%s, %s, %s)
        """
        self._execute_query(sql, (experiment_id, note, datetime.now()), fetch=False)
        self._execute_query(
            "UPDATE projects SET last_progress_at = %s, next_action = COALESCE(NULLIF(%s, ''), next_action), updated_at = %s WHERE id = %s",
            (datetime.now(), next_action, datetime.now(), experiment_id),
            fetch=False
        )
        logger.info(f"成功为实验 {experiment_id} 添加进度记录")

    def get_today(self):
        """返回今天最值得推进的项目和轻量概览。"""
        active = self._execute_query("""
            SELECT * FROM projects WHERE status = 'active'
            ORDER BY COALESCE(last_progress_at, start_date, created_at) ASC, updated_at ASC
        """)
        paused = self._execute_query("""
            SELECT * FROM projects WHERE status = 'paused'
            ORDER BY wake_at ASC, updated_at DESC
        """)
        focus = active[0] if active else None
        if focus:
            progress = self._execute_query("""
                SELECT created_at, note FROM progress_notes
                WHERE project_id = %s ORDER BY created_at DESC LIMIT 3
            """, (focus['id'],))
            focus = dict(focus)
            focus['recent_progress'] = progress
        due_paused = [item for item in paused if item.get('wake_at') and item['wake_at'] <= datetime.now().date()]
        return {
            'focus': focus,
            'active_count': len(active),
            'active': active,
            'paused_count': len(paused),
            'due_paused': due_paused[:3],
            'life_coach': self.get_life_coach()
        }

    def get_life_coach(self):
        """返回行动教练概览：进行中的周期、进度、最近验收记录与日历候选。"""
        rows = self._execute_query(
            "SELECT * FROM life_periods WHERE status='active' ORDER BY id DESC LIMIT 1"
        )
        active = rows[0] if rows else None
        result = {
            'active_period': active,
            'progress': {'world': 0, 'relationship': 0, 'business_external': 0},
            'recent_records': [],
            'calendar': {'event_count': 0, 'counts': {'world': 0, 'relationship': 0, 'business_external': 0}, 'candidates': []},
        }
        if not active:
            return result
        counts = self._execute_query("""
            SELECT category, COUNT(*) AS total FROM life_action_records
            WHERE period_id=%s GROUP BY category
        """, (active['id'],))
        for row in counts:
            result['progress'][row['category']] = row['total']
        records = self._execute_query("""
            SELECT r.id,r.period_id,r.category,r.title,r.source,r.calendar_observation_id,
                   r.note,r.business_checkin_id,r.completed_at,p.start_date,p.end_date
            FROM life_action_records r JOIN life_periods p ON p.id=r.period_id
            ORDER BY r.id DESC LIMIT 10
        """)
        result['recent_records'] = records
        result['calendar'] = self.get_calendar_candidates(active['start_date'], active['end_date'])
        return result

    def get_calendar_candidates(self, start_date, end_date):
        """返回日期范围内的未确认日历事件（按类别计数 + 列表）。"""
        allowed = ('world', 'relationship', 'business_external')
        rows = self._execute_query("""
            SELECT id,event_date,starts_at,ends_at,category,title
            FROM calendar_observations
            WHERE event_date BETWEEN %s AND %s AND category IN (%s,%s,%s) AND acknowledged_at IS NULL
            ORDER BY event_date, starts_at, id
        """, (start_date, end_date) + allowed)
        counts = {'world': 0, 'relationship': 0, 'business_external': 0}
        for row in rows:
            if row['category'] in counts:
                counts[row['category']] += 1
        return {'event_count': len(rows), 'counts': counts, 'candidates': rows}

    def create_life_period(self, start_date, end_date, targets, note=''):
        """新建一个行动周期；同一时间只保留一个进行中的周期。"""
        if start_date > end_date:
            raise ValueError('周期开始日期不能晚于结束日期')
        now = datetime.now()
        self._execute_query(
            "UPDATE life_periods SET status='archived', updated_at=%s WHERE status='active'",
            (now,), fetch=False
        )
        return self._execute_query("""
            INSERT INTO life_periods
            (start_date,end_date,world_target,relationship_target,business_external_target,
             status,note,created_at,updated_at)
            VALUES (%s,%s,%s,%s,%s,'active',%s,%s,%s)
        """, (start_date, end_date, targets['world'], targets['relationship'],
              targets['business_external'], note or None, now, now), fetch=False)

    def update_life_period(self, period_id, start_date, end_date, targets, note=''):
        """修改周期起止日期、目标数量或备注。"""
        if start_date > end_date:
            raise ValueError('周期开始日期不能晚于结束日期')
        self._execute_query("""
            UPDATE life_periods SET start_date=%s,end_date=%s,world_target=%s,
                relationship_target=%s,business_external_target=%s,note=%s,updated_at=%s
            WHERE id=%s
        """, (start_date, end_date, targets['world'], targets['relationship'],
              targets['business_external'], note or None, datetime.now(), period_id), fetch=False)

    def add_life_record(self, category, title='', note='', date_str=None,
                        calendar_observation_id=None):
        """不定时验收：为当前周期记录一次完成（可关联日历候选）。"""
        allowed = ('world', 'relationship', 'business_external')
        if category not in allowed:
            raise ValueError('不支持的行动类别')
        active = self._execute_query(
            "SELECT * FROM life_periods WHERE status='active' ORDER BY id DESC LIMIT 1"
        )
        if not active:
            raise ValueError('还没有进行中的行动周期，先规划一个')
        active = active[0]
        now = datetime.now()
        completed_at = now
        source = 'manual'
        calendar_title = None
        if calendar_observation_id:
            rows = self._execute_query("""
                SELECT id,event_date,category,title FROM calendar_observations
                WHERE id=%s AND acknowledged_at IS NULL
            """, (calendar_observation_id,))
            if not rows:
                raise ValueError('这条日历事件不存在或已经记录过')
            event = rows[0]
            if not (active['start_date'] <= event['event_date'] <= active['end_date']):
                raise ValueError('这条日历事件不在当前周期内')
            if event['category'] != category:
                raise ValueError('日历事件的类别与所选类别不一致')
            calendar_title = event['title']
            source = 'calendar'
            completed_at = datetime.combine(event['event_date'], now.time())
            self._execute_query(
                "UPDATE calendar_observations SET acknowledged_at=%s WHERE id=%s",
                (now, calendar_observation_id), fetch=False
            )
        elif date_str:
            try:
                completed_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                raise ValueError('完成日期格式应为 YYYY-MM-DD')
            completed_at = datetime.combine(completed_date, now.time())
        final_title = (title or calendar_title or '').strip()
        if not final_title:
            raise ValueError('请描述这次行动')
        if len(final_title) > 300:
            raise ValueError('行动描述不能超过300字')

        checkin_id = None
        if category == 'business_external':
            business = self._execute_query(
                "SELECT id,name FROM business_experiments WHERE status='active' ORDER BY id DESC LIMIT 1"
            )
            if business:
                evidence = f"[现实行动] {final_title}"
                if note.strip():
                    evidence += f"；{note.strip()}"
                checkin_id = self._execute_query("""
                    INSERT INTO business_checkins
                    (experiment_id,checkin_date,contacts,interviews,offers,paid_customers,
                     revenue,evidence,next_action,created_at)
                    VALUES (%s,%s,0,0,0,0,0,%s,'',%s)
                """, (business[0]['id'], completed_at.date(), evidence, now), fetch=False)
        return self._execute_query("""
            INSERT INTO life_action_records
            (period_id,category,title,source,calendar_observation_id,note,business_checkin_id,
             completed_at,created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (active['id'], category, final_title, source, calendar_observation_id,
              note.strip() or None, checkin_id, completed_at, now), fetch=False)

    def delete_life_record(self, record_id):
        """撤销一条验收记录；恢复日历候选并删除关联的商业打卡。"""
        rows = self._execute_query("SELECT * FROM life_action_records WHERE id=%s", (record_id,))
        if not rows:
            raise ValueError('这条记录不存在或已删除')
        record = rows[0]
        if record.get('calendar_observation_id'):
            self._execute_query(
                "UPDATE calendar_observations SET acknowledged_at=NULL WHERE id=%s",
                (record['calendar_observation_id'],), fetch=False
            )
        if record.get('business_checkin_id'):
            self._execute_query(
                "DELETE FROM business_checkins WHERE id=%s",
                (record['business_checkin_id'],), fetch=False
            )
        self._execute_query(
            "DELETE FROM life_action_records WHERE id=%s", (record_id,), fetch=False
        )

    def upsert_calendar_observations(self, events):
        """写入快捷指令提交的选定日历事件，只保留首版需要的字段。"""
        now = datetime.now()
        conn = self._get_connection()
        try:
            with conn.cursor() as cursor:
                for event in events:
                    cursor.execute("""
                        INSERT INTO calendar_observations
                            (source_event_id,event_date,starts_at,ends_at,category,title,received_at,updated_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                        ON DUPLICATE KEY UPDATE event_date=VALUES(event_date),starts_at=VALUES(starts_at),
                            ends_at=VALUES(ends_at),category=VALUES(category),title=VALUES(title),
                            updated_at=VALUES(updated_at)
                    """, (
                        event['id'], event['date'], event.get('start'), event.get('end'),
                        event.get('category'), event.get('title'), now, now
                    ))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def change_experiment_state(self, experiment_id: int, action: str,
                                wake_at=None, conclusion: str = ""):
        now = datetime.now()
        if action == 'pause':
            self._execute_query(
                "UPDATE projects SET status = 'paused', wake_at = %s, updated_at = %s WHERE id = %s AND status = 'active'",
                (wake_at, now, experiment_id), fetch=False
            )
        elif action == 'resume':
            active_count = self._execute_query(
                "SELECT COUNT(*) AS total FROM projects WHERE status = 'active'"
            )[0]['total']
            if active_count >= 3:
                raise ValueError('同时最多进行 3 个实验，请先暂停或结束一个')
            self._execute_query(
                "UPDATE projects SET status = 'active', wake_at = NULL, updated_at = %s WHERE id = %s AND status = 'paused'",
                (now, experiment_id), fetch=False
            )
        elif action == 'drop':
            self._execute_query("""
                UPDATE projects SET status = 'archived', outcome = 'dropped', conclusion = %s,
                    completed_at = %s, updated_at = %s WHERE id = %s AND status IN ('active', 'paused')
            """, (conclusion, now, now, experiment_id), fetch=False)
        else:
            raise ValueError('不支持的状态操作')
    
    def complete_experiment(self, experiment_id: int, 
                           skill_learned: str = "",
                           experience: str = "",
                           connection: str = ""):
        """完成实验并归档（更新状态而不是移动数据）"""
        # 获取实验信息
        sql = """
            SELECT * FROM projects WHERE id = %s AND status = 'active'
        """
        result = self._execute_query(sql, (experiment_id,))
        if not result:
            raise ValueError(f"未找到ID为 {experiment_id} 的进行中实验")
        
        exp = result[0]
        
        # 更新状态从 'active' 到 'archived'，并添加归档信息
        completed_at = datetime.now()
        sql = """
            UPDATE projects 
            SET status = 'archived', completed_at = %s, outcome = 'completed',
                skill_learned = %s, experience = %s, connection = %s,
                updated_at = %s
            WHERE id = %s
        """
        self._execute_query(
            sql,
            (completed_at, skill_learned, experience, connection, completed_at, experiment_id),
            fetch=False
        )
        
        # 进度记录不需要移动，因为它们已经通过project_id关联到projects表
        # 无论项目处于什么状态，进度记录都保留在progress_notes表中
        
        logger.info(f"实验 {experiment_id} 已归档（状态更新为archived）")
        return experiment_id  # 返回相同的ID，因为数据没有移动
    
    # ========== 项目档案馆操作 ==========
    
    def list_archive(self):
        """列出所有已归档的项目"""
        return self._load_json('archived')
    
    def get_statistics(self):
        """获取统计信息"""
        try:
            # 直接查询projects表，按状态分组统计
            sql = """
                SELECT status, COUNT(*) as count
                FROM projects
                GROUP BY status
            """
            rows = self._execute_query(sql)
            
            # 初始化计数
            incubator_count = 0
            active_count = 0
            archive_count = 0
            
            for row in rows:
                if row['status'] == 'concept':
                    incubator_count = row['count']
                elif row['status'] == 'active':
                    active_count = row['count']
                elif row['status'] == 'archived':
                    archive_count = row['count']
            
            return {
                'incubator_count': incubator_count,
                'active_count': active_count,
                'archive_count': archive_count,
                'total_explored': archive_count
            }
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            # 返回默认值
            return {
                'incubator_count': 0,
                'active_count': 0,
                'archive_count': 0,
                'total_explored': 0
            }

    # ========== 90天商业验证 ==========
    def create_business_experiment(self, name, customer, pain, offer_text, price,
                                   target_customers=10, target_revenue=5000):
        if self._execute_query("SELECT id FROM business_experiments WHERE status='active' LIMIT 1"):
            raise ValueError('同时只能进行一个90天商业实验，请先对当前实验做出判断')
        now = datetime.now()
        return self._execute_query("""
            INSERT INTO business_experiments
            (name,customer,pain,offer_text,price,target_customers,target_revenue,start_date,end_date,status,created_at,updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'active',%s,%s)
        """, (name, customer, pain, offer_text, price, target_customers, target_revenue,
              now.date(), (now + timedelta(days=90)).date(), now, now), fetch=False)

    def update_business_experiment(self, experiment_id, name, customer, pain, offer_text,
                                   price, target_customers, target_revenue):
        if not self._execute_query("SELECT id FROM business_experiments WHERE id=%s", (experiment_id,)):
            raise ValueError('未找到这个90天验证项目')
        self._execute_query("""
            UPDATE business_experiments SET name=%s,customer=%s,pain=%s,offer_text=%s,
                price=%s,target_customers=%s,target_revenue=%s,updated_at=%s WHERE id=%s
        """, (name, customer, pain, offer_text, price, target_customers,
              target_revenue, datetime.now(), experiment_id), fetch=False)

    def delete_business_experiment(self, experiment_id):
        if not self._execute_query("SELECT id FROM business_experiments WHERE id=%s", (experiment_id,)):
            raise ValueError('未找到这个90天验证项目')
        self._execute_query("DELETE FROM business_experiments WHERE id=%s", (experiment_id,), fetch=False)

    def add_business_checkin(self, experiment_id, contacts, interviews, offers,
                             paid_customers, revenue, evidence, next_action):
        if not self._execute_query("SELECT id FROM business_experiments WHERE id=%s AND status='active'", (experiment_id,)):
            raise ValueError('未找到进行中的商业实验')
        now = datetime.now()
        return self._execute_query("""
            INSERT INTO business_checkins
            (experiment_id,checkin_date,contacts,interviews,offers,paid_customers,revenue,evidence,next_action,created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (experiment_id, now.date(), contacts, interviews, offers, paid_customers,
              revenue, evidence, next_action, now), fetch=False)

    def add_business_review(self, experiment_id, repeated_pain, customer_behavior,
                            biggest_risk, next_test, decision):
        now = datetime.now()
        self._execute_query("""
            INSERT INTO business_reviews
            (experiment_id,review_date,repeated_pain,customer_behavior,biggest_risk,next_test,decision,created_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (experiment_id, now.date(), repeated_pain, customer_behavior, biggest_risk,
              next_test, decision, now), fetch=False)
        status = 'closed' if decision == 'stop' else 'active'
        self._execute_query("UPDATE business_experiments SET status=%s,decision=%s,updated_at=%s WHERE id=%s",
                            (status, decision, now, experiment_id), fetch=False)

    def get_business_dashboard(self):
        rows = self._execute_query("SELECT * FROM business_experiments WHERE status='active' ORDER BY id DESC LIMIT 1")
        current = rows[0] if rows else None
        history = self._execute_query("SELECT * FROM business_experiments WHERE status='closed' ORDER BY updated_at DESC LIMIT 10")
        if not current:
            return {'current': None, 'history': history}
        totals = self._execute_query("""
            SELECT COALESCE(SUM(contacts),0) contacts, COALESCE(SUM(interviews),0) interviews,
                   COALESCE(SUM(offers),0) offers, COALESCE(SUM(paid_customers),0) paid_customers,
                   COALESCE(SUM(revenue),0) revenue, COUNT(DISTINCT checkin_date) checkin_days
            FROM business_checkins WHERE experiment_id=%s
        """, (current['id'],))[0]
        recent = self._execute_query("SELECT * FROM business_checkins WHERE experiment_id=%s ORDER BY id DESC LIMIT 7", (current['id'],))
        reviews = self._execute_query("SELECT * FROM business_reviews WHERE experiment_id=%s ORDER BY id DESC LIMIT 4", (current['id'],))
        current = dict(current)
        current['days_left'] = max(0, (current['end_date'] - datetime.now().date()).days)
        return {'current': current, 'totals': totals, 'recent': recent, 'reviews': reviews, 'history': history}
