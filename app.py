#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
三分钟热情项目管理系统 - Web界面
"""

from flask import Flask, render_template, request, jsonify
from datetime import datetime, timedelta
from decimal import Decimal
import hmac
import os
import sys
from health_context import HealthContextClient

# 尝试加载.env文件（如果安装了python-dotenv）
try:
    from dotenv import load_dotenv
    load_dotenv()  # 加载.env文件中的环境变量
except ImportError:
    # 如果没有安装python-dotenv，忽略错误
    pass

# 检测是否为Serverless环境
is_serverless = bool(
    os.environ.get('TENCENTCLOUD_RUNENV') or 
    os.environ.get('SCF_RUNTIME') or 
    os.environ.get('SERVERLESS')
)

# 创建Flask应用
app = Flask(__name__)

# 配置日志（简化，避免阻塞）
if is_serverless:
    import logging
    logging.basicConfig(level=logging.ERROR, stream=sys.stderr)
    app.logger.setLevel(logging.ERROR)
else:
    import logging
    logging.basicConfig(level=logging.INFO)
    app.logger.setLevel(logging.INFO)

# 延迟初始化ProjectManager
pm = None
health_context_client = HealthContextClient()

def get_project_manager():
    """获取ProjectManager实例（懒加载）- 仅使用MySQL版本"""
    global pm
    if pm is None:
        # MySQL配置（从环境变量读取，确保安全性）
        mysql_host = os.environ.get('MYSQL_HOST')
        mysql_port = int(os.environ.get('MYSQL_PORT', '3306'))
        mysql_user = os.environ.get('MYSQL_USER', 'root')
        mysql_password = os.environ.get('MYSQL_PASSWORD')
        mysql_database = os.environ.get('MYSQL_DATABASE', 'threemins')
        
        # 检查必需的配置
        if not mysql_host:
            raise RuntimeError("请设置环境变量 MYSQL_HOST")
        if not mysql_password:
            raise RuntimeError("请设置环境变量 MYSQL_PASSWORD")
        
        # 使用MySQL
        from project_manager_mysql import ProjectManagerMySQL
        pm = ProjectManagerMySQL(
            host=mysql_host,
            port=mysql_port,
            user=mysql_user,
            password=mysql_password,
            database=mysql_database
        )
        if not is_serverless:
            app.logger.info("使用MySQL数据库存储")
    return pm


@app.route('/')
def index():
    """主页"""
    return render_template('index.html')


@app.route('/api/incubator', methods=['GET'])
def get_incubator():
    """获取兴趣孵化池列表"""
    try:
        pm = get_project_manager()
        # 获取分页参数
        page = request.args.get('page', type=int, default=1)
        per_page = request.args.get('per_page', type=int, default=10)
        
        result = pm._load_json(pm.incubator_file, page=page, per_page=per_page)
        
        # 如果是分页结果，转换items中的Decimal
        if isinstance(result, dict):
            result['items'] = convert_decimals(result['items'])
            return jsonify(result)
        else:
            # 兼容旧接口（无分页）
            ideas = convert_decimals(result)
            return jsonify(ideas)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/incubator', methods=['POST'])
def add_incubator():
    """添加想法到兴趣孵化池"""
    try:
        data = request.json
        idea = data.get('idea', '')
        notes = data.get('notes', '')
        if idea:
            pm = get_project_manager()
            idea_id = pm.add_to_incubator(idea, notes)
            return jsonify({'success': True})
        return jsonify({'success': False, 'error': '想法不能为空'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/incubator/<int:idea_id>', methods=['DELETE'])
def remove_incubator(idea_id):
    """从兴趣孵化池移除想法"""
    try:
        pm = get_project_manager()
        pm.remove_from_incubator(idea_id)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def convert_decimals(obj):
    """递归转换Decimal类型为float"""
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {key: convert_decimals(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [convert_decimals(item) for item in obj]
    else:
        return obj

@app.route('/api/experiments', methods=['GET'])
def get_experiments():
    """获取进行中的实验列表"""
    try:
        pm = get_project_manager()
        # 获取分页参数
        page = request.args.get('page', type=int, default=1)
        per_page = request.args.get('per_page', type=int, default=10)
        
        result = pm._load_json(pm.active_file, page=page, per_page=per_page)
        
        # 判断是分页结果还是列表结果
        if isinstance(result, dict):
            experiments = result['items']
            is_paginated = True
        else:
            experiments = result
            is_paginated = False
        
        # MySQL版本已经通过SQL查询过滤了active状态
        # 计算剩余天数
        now = datetime.now()
        for exp in experiments:
            end_date_str = exp.get('end_date', '')
            if isinstance(end_date_str, str):
                try:
                    end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                    days_left = (end_date - now).days
                    exp['days_left'] = days_left
                except Exception as e:
                    app.logger.warning(f"解析日期失败: {end_date_str}, 错误: {e}")
                    exp['days_left'] = 0
            else:
                exp['days_left'] = 0
        
        # 确保所有Decimal类型都被转换
        experiments = convert_decimals(experiments)
        
        app.logger.info(f"返回 {len(experiments)} 个进行中的实验")
        
        # 如果是分页结果，返回分页格式
        if is_paginated:
            result['items'] = experiments
            return jsonify(result)
        else:
            return jsonify(experiments)
    except Exception as e:
        app.logger.exception('获取实验列表失败')
        return jsonify({'error': '暂时无法加载实验列表'}), 500


@app.route('/api/experiments', methods=['POST'])
def start_experiment():
    """启动新实验"""
    try:
        data = request.json
        idea_id = data.get('idea_id')
        idea_text = data.get('idea', '')
        goal = data.get('goal', '')
        budget = float(data.get('budget', 0))
        days = int(data.get('days', 7))
        next_action = data.get('next_action', '').strip()
        
        if not goal or (not idea_id and not idea_text.strip()):
            return jsonify({'success': False, 'error': '实验名称和验证目标不能为空'}), 400
        if days < 1 or days > 90:
            return jsonify({'success': False, 'error': '实验天数应在 1 到 90 天之间'}), 400
        
        # 将idea_id转换为整数（如果提供）
        if idea_id:
            try:
                idea_id = int(idea_id)
            except (ValueError, TypeError):
                idea_id = None
        
        pm = get_project_manager()
        exp_id = pm.start_experiment(
            idea_id=idea_id,
            idea_text=idea_text,
            goal=goal,
            budget=budget,
            duration_days=days,
            next_action=next_action
        )
        return jsonify({'success': True, 'id': exp_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/experiments/paused', methods=['GET'])
def get_paused_experiments():
    """获取暂停中的实验。"""
    try:
        result = get_project_manager()._load_json('paused', page=1, per_page=50)
        result['items'] = convert_decimals(result['items'])
        return jsonify(result)
    except Exception:
        app.logger.exception('获取暂停实验失败')
        return jsonify({'error': '暂时无法加载暂停实验'}), 500


@app.route('/api/experiments/<int:exp_id>/progress', methods=['POST'])
def add_progress(exp_id):
    """添加进度记录"""
    try:
        data = request.json
        note = data.get('note', '').strip()
        next_action = data.get('next_action', '').strip()
        if note:
            pm = get_project_manager()
            pm.add_progress_note(exp_id, note, next_action)
            return jsonify({'success': True})
        return jsonify({'success': False, 'error': '进度记录不能为空'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/experiments/<int:exp_id>/complete', methods=['POST'])
def complete_experiment(exp_id):
    """完成实验"""
    try:
        data = request.json
        skill = data.get('skill', '')
        experience = data.get('experience', '')
        connection = data.get('connection', '')
        
        pm = get_project_manager()
        archive_id = pm.complete_experiment(
            exp_id,
            skill_learned=skill,
            experience=experience,
            connection=connection
        )
        return jsonify({'success': True, 'id': archive_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/archive', methods=['GET'])
def get_archive():
    """获取项目档案馆列表"""
    try:
        pm = get_project_manager()
        # 获取分页参数
        page = request.args.get('page', type=int, default=1)
        per_page = request.args.get('per_page', type=int, default=10)
        
        result = pm._load_json(pm.archive_file, page=page, per_page=per_page)
        
        # 如果是分页结果，转换items中的Decimal
        if isinstance(result, dict):
            result['items'] = convert_decimals(result['items'])
            return jsonify(result)
        else:
            # 兼容旧接口（无分页）
            archive = convert_decimals(result)
            return jsonify(archive)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/archive/<int:archive_id>', methods=['GET'])
def get_archive_item(archive_id):
    """获取单个归档项目详情"""
    try:
        pm = get_project_manager()
        archive = pm._load_json(pm.archive_file)
        item = next((a for a in archive if a['id'] == archive_id), None)
        if item:
            item = convert_decimals(item)
            return jsonify(item)
        return jsonify({'error': '未找到归档项目'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/archive/<int:archive_id>', methods=['DELETE'])
def delete_archive_item(archive_id):
    """删除归档项目"""
    try:
        pm = get_project_manager()
        # MySQL版本：直接删除数据库记录（使用统一的projects表）
        sql = "DELETE FROM projects WHERE id = %s AND status = 'archived'"
        pm._execute_query(sql, (archive_id,), fetch=False)
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/experiments/<int:exp_id>', methods=['GET'])
def get_experiment(exp_id):
    """获取单个实验详情"""
    try:
        pm = get_project_manager()
        experiments = pm._load_json(pm.active_file)
        exp = next((e for e in experiments if e['id'] == exp_id), None)
        if exp:
            # 计算剩余天数
            end_date_str = exp.get('end_date', '')
            if isinstance(end_date_str, str):
                try:
                    end_date = datetime.strptime(end_date_str, '%Y-%m-%d')
                    days_left = (end_date - datetime.now()).days
                    exp['days_left'] = days_left
                except:
                    exp['days_left'] = 0
            else:
                exp['days_left'] = 0
            exp = convert_decimals(exp)
            return jsonify(exp)
        return jsonify({'error': '未找到实验'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/stats', methods=['GET'])
def get_stats():
    """获取统计信息"""
    try:
        pm = get_project_manager()
        stats = pm.get_statistics()
        stats = convert_decimals(stats)
        return jsonify(stats)
    except Exception as e:
        app.logger.exception('获取统计信息失败')
        return jsonify({'error': '暂时无法加载统计信息'}), 500


@app.route('/api/today', methods=['GET'])
def get_today():
    """今天的行动首页。"""
    try:
        data = convert_decimals(get_project_manager().get_today())
        data['health_context'] = health_context_client.get()
        return jsonify(data)
    except Exception:
        app.logger.exception('获取今日行动失败')
        return jsonify({'error': '暂时无法加载今日行动'}), 500


def _parse_date(value, label):
    """把 YYYY-MM-DD 字符串解析成 date，失败时抛出可读错误。"""
    if not value:
        raise ValueError(f'请选择{label}')
    try:
        return datetime.strptime(str(value), '%Y-%m-%d').date()
    except ValueError:
        raise ValueError(f'{label}格式应为 YYYY-MM-DD')


def _life_targets(raw_targets):
    """解析周期目标数量，非法值一律抛错。"""
    targets = raw_targets or {}
    parsed = {}
    for key in ('world', 'relationship', 'business_external'):
        try:
            value = int(targets.get(key, 0))
        except (TypeError, ValueError):
            raise ValueError('目标数量必须是整数')
        if value < 0:
            raise ValueError('目标数量不能为负数')
        parsed[key] = value
    return parsed


@app.route('/api/life/periods', methods=['POST'])
def create_life_period():
    """新建一个行动周期；旧的进行中周期自动归档。"""
    try:
        data = request.get_json(silent=True) or {}
        start_date = _parse_date(data.get('start_date'), '开始日期')
        end_date = _parse_date(data.get('end_date'), '结束日期')
        period_id = get_project_manager().create_life_period(
            start_date, end_date, _life_targets(data.get('targets')),
            str(data.get('note', '')).strip()
        )
        life_coach = convert_decimals(get_project_manager().get_life_coach())
        return jsonify({'success': True, 'period_id': period_id, 'life_coach': life_coach})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('创建行动周期失败')
        return jsonify({'success': False, 'error': '周期创建失败，请稍后再试'}), 500


@app.route('/api/life/periods/<int:period_id>', methods=['PUT'])
def update_life_period(period_id):
    """修改行动周期的日期、目标数量或备注。"""
    try:
        data = request.get_json(silent=True) or {}
        start_date = _parse_date(data.get('start_date'), '开始日期')
        end_date = _parse_date(data.get('end_date'), '结束日期')
        get_project_manager().update_life_period(
            period_id, start_date, end_date, _life_targets(data.get('targets')),
            str(data.get('note', '')).strip()
        )
        life_coach = convert_decimals(get_project_manager().get_life_coach())
        return jsonify({'success': True, 'life_coach': life_coach})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('修改行动周期失败')
        return jsonify({'success': False, 'error': '周期修改失败，请稍后再试'}), 500


@app.route('/api/life/records', methods=['POST'])
def add_life_record():
    """不定时验收：为当前周期记录一次完成，可关联日历候选。"""
    try:
        data = request.get_json(silent=True) or {}
        calendar_id = data.get('calendar_observation_id')
        record_id = get_project_manager().add_life_record(
            str(data.get('category', '')).strip(),
            str(data.get('title', '')).strip(),
            str(data.get('note', '')).strip(),
            date_str=str(data.get('date', '') or '').strip(),
            calendar_observation_id=int(calendar_id) if calendar_id else None
        )
        life_coach = convert_decimals(get_project_manager().get_life_coach())
        return jsonify({'success': True, 'record_id': record_id, 'life_coach': life_coach})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('记录行动完成失败')
        return jsonify({'success': False, 'error': '记录失败，请稍后再试'}), 500


@app.route('/api/life/records/<int:record_id>', methods=['DELETE'])
def delete_life_record(record_id):
    """撤销一条验收记录。"""
    try:
        get_project_manager().delete_life_record(record_id)
        life_coach = convert_decimals(get_project_manager().get_life_coach())
        return jsonify({'success': True, 'life_coach': life_coach})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('撤销验收记录失败')
        return jsonify({'success': False, 'error': '撤销失败，请稍后再试'}), 500


@app.route('/api/life/calendar-candidates', methods=['GET'])
def get_life_calendar_candidates():
    """按日期范围返回未确认的日历候选（规划周期时做参考）。"""
    try:
        start_date = _parse_date(request.args.get('start'), '开始日期')
        end_date = _parse_date(request.args.get('end'), '结束日期')
        return jsonify(get_project_manager().get_calendar_candidates(start_date, end_date))
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('查询日历候选失败')
        return jsonify({'success': False, 'error': '日历查询失败，请稍后再试'}), 500


def _shortcut_authorized():
    """只允许持有个人快捷指令令牌的设备写入日历候选事实。"""
    expected = os.environ.get('LIFE_SHORTCUT_TOKEN', '')
    provided = request.headers.get('Authorization', '')
    if not expected:
        return None
    return hmac.compare_digest(provided, 'Bearer ' + expected)


@app.route('/api/life/calendar-events', methods=['POST'])
def import_calendar_events():
    """供 iPhone 快捷指令使用的窄写入接口。"""
    if _shortcut_authorized() is None:
        return jsonify({'success': False, 'error': '日历同步尚未配置'}), 503
    if not _shortcut_authorized():
        return jsonify({'success': False, 'error': '未授权的日历同步请求'}), 401
    try:
        data = request.get_json(silent=True) or {}
        raw_events = data.get('events')
        if not isinstance(raw_events, list) or len(raw_events) > 50:
            return jsonify({'success': False, 'error': '日历事件格式不正确'}), 400
        events = []
        for item in raw_events:
            if not isinstance(item, dict):
                return jsonify({'success': False, 'error': '日历事件格式不正确'}), 400
            event_id = str(item.get('id', '')).strip()
            event_date = str(item.get('date', '')).strip()
            if not event_id or len(event_id) > 255 or len(event_date) != 10:
                return jsonify({'success': False, 'error': '日历事件缺少有效标识或日期'}), 400
            datetime.strptime(event_date, '%Y-%m-%d')
            title = str(item.get('title', '')).strip()
            category = str(item.get('category', '')).strip()
            start = str(item.get('start', '')).strip()
            end = str(item.get('end', '')).strip()
            if len(title) > 300 or len(category) > 32 or len(start) > 40 or len(end) > 40:
                return jsonify({'success': False, 'error': '日历事件字段过长'}), 400
            events.append({
                'id': event_id, 'date': event_date, 'title': title or None,
                'category': category or None, 'start': start or None, 'end': end or None
            })
        get_project_manager().upsert_calendar_observations(events)
        return jsonify({'success': True, 'count': len(events)})
    except ValueError:
        return jsonify({'success': False, 'error': '日历日期应为 YYYY-MM-DD'}), 400
    except Exception:
        app.logger.exception('同步日历事件失败')
        return jsonify({'success': False, 'error': '日历同步失败，请稍后再试'}), 500


@app.route('/api/experiments/<int:exp_id>/state', methods=['POST'])
def change_experiment_state(exp_id):
    """暂停、恢复或停止一个实验。"""
    try:
        data = request.get_json(silent=True) or {}
        action = data.get('action', '')
        wake_at = data.get('wake_at') or None
        if wake_at:
            wake_at = datetime.strptime(wake_at, '%Y-%m-%d').date()
        conclusion = data.get('conclusion', '').strip()
        get_project_manager().change_experiment_state(exp_id, action, wake_at, conclusion)
        return jsonify({'success': True})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('更新实验状态失败')
        return jsonify({'success': False, 'error': '状态更新失败'}), 500


@app.route('/api/business', methods=['GET'])
def get_business_dashboard():
    try:
        return jsonify(convert_decimals(get_project_manager().get_business_dashboard()))
    except Exception:
        app.logger.exception('加载90天验证失败')
        return jsonify({'error': '暂时无法加载90天验证'}), 500


@app.route('/api/business', methods=['POST'])
def create_business_experiment():
    try:
        data = request.get_json(silent=True) or {}
        required = ('name', 'customer', 'pain', 'offer_text')
        if any(not str(data.get(key, '')).strip() for key in required):
            return jsonify({'success': False, 'error': '请完整填写客户、痛点和报价假设'}), 400
        experiment_id = get_project_manager().create_business_experiment(
            data['name'].strip(), data['customer'].strip(), data['pain'].strip(),
            data['offer_text'].strip(), float(data.get('price', 0)),
            int(data.get('target_customers', 10)), float(data.get('target_revenue', 5000)))
        return jsonify({'success': True, 'id': experiment_id})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('创建90天验证失败')
        return jsonify({'success': False, 'error': '创建失败，请稍后再试'}), 500


@app.route('/api/business/<int:experiment_id>', methods=['PUT'])
def update_business_experiment(experiment_id):
    try:
        data = request.get_json(silent=True) or {}
        required = ('name', 'customer', 'pain', 'offer_text')
        if any(not str(data.get(key, '')).strip() for key in required):
            return jsonify({'success': False, 'error': '请完整填写客户、痛点和报价假设'}), 400
        get_project_manager().update_business_experiment(
            experiment_id, data['name'].strip(), data['customer'].strip(), data['pain'].strip(),
            data['offer_text'].strip(), float(data.get('price', 0)),
            int(data.get('target_customers', 10)), float(data.get('target_revenue', 5000)))
        return jsonify({'success': True})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('修改90天验证失败')
        return jsonify({'success': False, 'error': '修改失败，请稍后再试'}), 500


@app.route('/api/business/<int:experiment_id>', methods=['DELETE'])
def delete_business_experiment(experiment_id):
    try:
        get_project_manager().delete_business_experiment(experiment_id)
        return jsonify({'success': True})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 404
    except Exception:
        app.logger.exception('删除90天验证失败')
        return jsonify({'success': False, 'error': '删除失败，请稍后再试'}), 500


@app.route('/api/business/<int:experiment_id>/checkins', methods=['POST'])
def add_business_checkin(experiment_id):
    try:
        data = request.get_json(silent=True) or {}
        get_project_manager().add_business_checkin(
            experiment_id, int(data.get('contacts', 0)), int(data.get('interviews', 0)),
            int(data.get('offers', 0)), int(data.get('paid_customers', 0)),
            float(data.get('revenue', 0)), str(data.get('evidence', '')).strip(),
            str(data.get('next_action', '')).strip())
        return jsonify({'success': True})
    except ValueError as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception:
        app.logger.exception('商业打卡失败')
        return jsonify({'success': False, 'error': '打卡失败，请稍后再试'}), 500


@app.route('/api/business/<int:experiment_id>/reviews', methods=['POST'])
def add_business_review(experiment_id):
    try:
        data = request.get_json(silent=True) or {}
        decision = data.get('decision', '')
        if decision not in ('continue', 'adjust', 'stop') or not str(data.get('next_test', '')).strip():
            return jsonify({'success': False, 'error': '请选择判断并填写下周唯一验证目标'}), 400
        get_project_manager().add_business_review(
            experiment_id, str(data.get('repeated_pain', '')).strip(),
            str(data.get('customer_behavior', '')).strip(), str(data.get('biggest_risk', '')).strip(),
            str(data['next_test']).strip(), decision)
        return jsonify({'success': True})
    except Exception:
        app.logger.exception('商业复盘失败')
        return jsonify({'success': False, 'error': '复盘保存失败，请稍后再试'}), 500


# 如果直接运行此文件，启动开发服务器
# 根据腾讯云文档：Web Function必须监听0.0.0.0:9000
if __name__ == '__main__':
    # Serverless环境：监听0.0.0.0:9000
    # 本地开发：监听127.0.0.1:9000
    if os.environ.get('TENCENTCLOUD_RUNENV') or os.environ.get('SCF_RUNTIME'):
        # Serverless环境
        app.run(host='0.0.0.0', port=9000)
    else:
        # 本地开发环境
        app.run(debug=True, host='127.0.0.1', port=9000)
