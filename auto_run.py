# -*- coding: utf-8 -*-
"""
全自动定时调度脚本（auto_run.py）
====================================
功能：爬虫 → AI总结 → 数据库推送 → 清理 output 文件
由 Windows 任务计划程序定时触发，一次性运行，完成后自动退出。

⚠️  注意：
  - 本脚本直接调用项目内部模块，不依赖文件监控（watchdog）
  - 爬虫同步写文件完成后，才读取 output 目录，无时序问题
  - 运行日志保存在项目根目录：auto_run_YYYYMMDD_HHMMSS.log
"""
import asyncio
import os
import sys
import time
import logging
import argparse
from datetime import datetime, timedelta

# =====================================================================
# 【重要】切换到项目根目录，确保所有相对路径（.env、config/ 等）正确
# =====================================================================
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(PROJECT_DIR)

# 配置本次运行的日志
log_filename = f"auto_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_filename, encoding='utf-8')
    ]
)
logger = logging.getLogger("auto_run")


# =====================================================================
# 📌 【爬虫配置区域 —— 在这里修改关键词、站点、数量等参数】
# =====================================================================

# 多分类关键词配置（每个分类独立筛选，互不影响）
# 格式：{"分类名称": "关键词表达式", ...}
KEYWORD_CATEGORIES = {
        "tier1": """
    (比亚迪 OR 吉利 OR 奇瑞 OR 长城 OR 长安 OR 上汽 OR 小鹏 OR 理想 OR 小米 OR 零跑 OR 广汽 OR 鸿蒙智行 OR 问界 OR 智界 OR 享界 OR 尊界 OR 尚界 OR 奕境 OR 启境 OR 蔚来 OR 五菱 OR 大众 OR 特斯拉 OR 丰田 OR 日产 OR 通用 OR 宝马 OR 奥迪 OR 奔驰 OR 本田 OR 沃尔沃 OR 福特 OR 捷豹路虎 OR 博世 OR Bosch OR ZF OR 采埃孚 OR 耐世特 OR 格陆博 OR 中鼎股份 OR Continental OR 大陆 OR AUMOVIO OR 欧摩威 OR 弗迪科技 OR 伯特利 OR 拓普 OR 保隆 OR 孔辉 OR 京西智行 OR 科博达 OR 舜宇 OR 联创电子 OR 欧菲光 OR 丘钛科技 OR 德赛西威 OR 经纬恒润 OR 华为 OR 大疆车载 OR DJI OR 纵目科技 OR 禾赛科技 OR 速腾聚创 OR 图达通 OR 镭神智能 OR 探维科技 OR 大疆览沃 OR 北醒 OR 森思泰克 OR 行易道 OR 华域汽车 OR 福瑞泰克 OR Versigent OR 维智捷 OR 沪光股份 OR 豪达 OR 双飞 OR 莱尼 OR 民康 OR 得润电子 OR 永鼎 OR 长春捷翼 OR 昆山沪光 OR 宁德时代 OR 弗迪电池 OR 中创新航 OR 国轩高科 OR 亿纬锂能 OR 蜂巢能源 OR 欣旺达 OR 弗迪动力 OR 汇川联合动力 OR 麦格纳 OR Magna OR 法雷奥 OR Valeo OR Mobileye OR 电装 OR Denso OR 海拉 OR 弗吉亚 OR 矢崎 OR Yazaki OR 李尔 OR Nidec OR 尼得科 OR 华为车BU OR 华为乾崑 OR Momenta OR 轻舟智航 OR 元戎启行 OR 毫末智行 OR 卓驭科技 OR 知行科技 OR 宏景智驾 OR 智驾科技 OR MAXIEYE OR 佑驾创新 OR MINIEYE OR 易航智能 OR 中科创达 OR 东软睿驰 OR 地平线 OR "Horizon Robotics" OR 华为海思 OR 昇腾 OR 黑芝麻智能 OR 芯驰科技 OR SemiDrive)
    AND 
    (出海 OR 出口 OR 海外销售 OR 海外市场 OR 海外交付 OR 海外上市 OR 海外渠道 OR 海外经销商 OR 海外订单 OR 海外销量 OR 买厂 OR 建厂 OR 扩产 OR 投产 OR 新工厂 OR 生产基地 OR 海外工厂 OR 海外布局 OR 海外研发中心 OR 海外销售网络 OR 本地化生产 OR 本地化供应链 OR KD工厂 OR CKD OR SKD OR 海外子公司 OR 战略合作 OR 合作协议 OR 联合开发 OR 联合研发 OR 技术合作 OR 供应合作 OR 平台合作 OR 生态合作 OR 投资 OR 增资 OR 参股 OR 买股权 OR 收购 OR 并购 OR 股权转让 OR 资产收购 OR 控股 OR 入股 OR 出售资产 OR 剥离 OR 重组 OR 整合 OR 新车发布 OR 产品规划 OR 召回 OR 停产 OR 裁员 OR 亏损 OR 处罚 OR 诉讼 OR 调查 OR 事故 OR 质量问题 OR 供应中断 OR 管理层变动 OR 破产 OR 关厂 OR 新品发布 OR 新产品发布 OR 技术发布 OR 解决方案发布 OR 平台发布 OR 产品升级 OR 技术升级 OR 下一代产品 OR 新一代系统 OR 首发 OR 亮相 OR 发布会 OR 量产 OR 实现量产 OR 批量供货 OR 批量交付 OR 获得定点 OR 项目定点 OR 客户定点 OR 平台定点 OR 进入供应链 OR 配套 OR 搭载 OR 装车 OR 首搭 OR 上车 OR 应用于新车型 OR 供应某车型)
    """,
        "competitor": """
    (安费诺 OR Amphenol OR 莫仕 OR Molex OR 安波福 OR Aptiv OR 罗森伯格 OR Rosenberger OR 中航光电 OR 立讯精密 OR 电连技术 OR 天海电子 OR 永贵电器 OR 徕木股份 OR 瑞可达 OR 思索科技 OR 鼎通科技 OR 胡连电子 OR 维峰电子 OR 合兴电子 OR 壹连科技 OR 奥海 OR 巴斯巴)
    AND 
    (新产品 OR 新品发布 OR 技术发布 OR 解决方案发布 OR 产品升级 OR 新一代 OR 平台化产品 OR 通过认证 OR 通过测试 OR 通过验证 OR 获得定点 OR 项目定点 OR 客户定点 OR 平台定点 OR 新增订单 OR 新订单 OR 项目订单 OR 进入供应链 OR 供应商资格 OR 成为供应商 OR 量产 OR 实现量产 OR 批量供货 OR 批量交付 OR 开始供货 OR 首批交付 OR 规模化交付 OR 前装量产 OR 装车 OR 上车 OR 首搭 OR 搭载 OR 配套 OR 产能 OR 扩产 OR 新建工厂 OR 生产基地 OR 制造基地 OR 产业基地 OR 项目投产 OR 项目开工 OR 项目落地 OR 产线建设 OR 产能释放 OR 达产 OR 量产基地 OR 自动化产线 OR 爬坡 OR 战略合作 OR 合作协议 OR 联合开发 OR 联合研发 OR 技术合作 OR 供应合作 OR 平台合作 OR 生态合作 OR 投资 OR 增资 OR 参股 OR 买股权 OR 收购 OR 并购 OR 股权转让 OR 资产收购 OR 控股 OR 入股 OR 出售资产 OR 剥离 OR 重组 OR 整合 OR 海外定点 OR 海外订单 OR 海外项目 OR 海外客户 OR 海外工厂 OR 海外生产基地 OR 海外投产 OR 海外扩产 OR 本地化生产 OR 本地化供应 OR 进入海外供应链 OR 获得国际车企定点 OR 获得海外车企订单 OR 海外收入增长 OR 海外营收占比)
    """,
        "commodities": """
            ()""",
        "exchange": """
          ()""",
        "retail": """
          ()""",
        "policy": """
        (比亚迪 OR 吉利 OR 奇瑞 OR 长城 OR 长安 OR 上汽 OR 小鹏 OR 理想 OR 小米 OR 零跑 OR 广汽 OR 鸿蒙智行 OR 问界 OR 智界 OR 享界 OR 尊界 OR 尚界 OR 奕境 OR 启境 OR 蔚来 OR 五菱 OR 大众 OR 特斯拉 OR 丰田 OR 日产 OR 通用 OR 宝马 OR 奥迪 OR 奔驰 OR 本田 OR 沃尔沃 OR 福特 OR 捷豹路虎 OR 博世 OR Bosch OR ZF OR 采埃孚 OR 耐世特 OR 格陆博 OR 中鼎股份 OR Continental OR 大陆 OR AUMOVIO OR 欧摩威 OR 弗迪科技 OR 伯特利 OR 拓普 OR 保隆 OR 孔辉 OR 京西智行 OR 科博达 OR 舜宇 OR 联创电子 OR 欧菲光 OR 丘钛科技 OR 德赛西威 OR 经纬恒润 OR 华为 OR 大疆车载 OR DJI OR 纵目科技 OR 禾赛科技 OR 速腾聚创 OR 图达通 OR 镭神智能 OR 探维科技 OR 大疆览沃 OR 北醒 OR 森思泰克 OR 行易道 OR 华域汽车 OR 福瑞泰克 OR Versigent OR 维智捷 OR 沪光股份 OR 豪达 OR 双飞 OR 莱尼 OR 民康 OR 得润电子 OR 永鼎 OR 长春捷翼 OR 昆山沪光 OR 宁德时代 OR 弗迪电池 OR 中创新航 OR 国轩高科 OR 亿纬锂能 OR 蜂巢能源 OR 欣旺达 OR 弗迪动力 OR 汇川联合动力 OR 麦格纳 OR Magna OR 法雷奥 OR Valeo OR Mobileye OR 电装 OR Denso OR 海拉 OR 弗吉亚 OR 矢崎 OR Yazaki OR 李尔 OR Nidec OR 尼得科 OR 华为车BU OR 华为乾崑 OR Momenta OR 轻舟智航 OR 元戎启行 OR 毫末智行 OR 卓驭科技 OR 知行科技 OR 宏景智驾 OR 智驾科技 OR MAXIEYE OR 佑驾创新 OR MINIEYE OR 易航智能 OR 中科创达 OR 东软睿驰 OR 地平线 OR "Horizon Robotics" OR 华为海思 OR 昇腾 OR 黑芝麻智能 OR 芯驰科技 OR SemiDrive)
        AND 
        (出海 OR 出口 OR 海外销售 OR 海外市场 OR 海外交付 OR 海外上市 OR 海外渠道 OR 海外经销商 OR 海外订单 OR 海外销量 OR 买厂 OR 建厂 OR 扩产 OR 投产 OR 新工厂 OR 生产基地 OR 海外工厂 OR 海外布局 OR 海外研发中心 OR 海外销售网络 OR 本地化生产 OR 本地化供应链 OR KD工厂 OR CKD OR SKD OR 海外子公司 OR 战略合作 OR 合作协议 OR 联合开发 OR 联合研发 OR 技术合作 OR 供应合作 OR 平台合作 OR 生态合作 OR 投资 OR 增资 OR 参股 OR 买股权 OR 收购 OR 并购 OR 股权转让 OR 资产收购 OR 控股 OR 入股 OR 出售资产 OR 剥离 OR 重组 OR 整合 OR 新车发布 OR 产品规划 OR 召回 OR 停产 OR 裁员 OR 亏损 OR 处罚 OR 诉讼 OR 调查 OR 事故 OR 质量问题 OR 供应中断 OR 管理层变动 OR 破产 OR 关厂 OR 新品发布 OR 新产品发布 OR 技术发布 OR 解决方案发布 OR 平台发布 OR 产品升级 OR 技术升级 OR 下一代产品 OR 新一代系统 OR 首发 OR 亮相 OR 发布会 OR 量产 OR 实现量产 OR 批量供货 OR 批量交付 OR 获得定点 OR 项目定点 OR 客户定点 OR 平台定点 OR 进入供应链 OR 配套 OR 搭载 OR 装车 OR 首搭 OR 上车 OR 应用于新车型 OR 供应某车型)
        """,
        "technique": """
            (量产 OR 上车 OR 搭载 OR 升级 OR 突破 OR 应用 OR 装车 OR 测试)
            AND 
            (L3 OR L4 OR NOA OR 高阶智驾 OR 智驾大模型 OR 激光雷达 OR 毫米波雷达 OR 4D毫米波雷达 OR 摄像头 OR 智驾芯片 OR 算力平台 OR 无人驾驶试点 OR 智能网联汽车政策 OR 自动驾驶上路许可 OR L3法规 OR 智能网联示范区 OR 车路协同政策 OR Robotaxi政策 OR 线控 OR 空气悬架 OR 空悬 OR EMB OR 固态电池 OR 半固态电池 OR 钠离子电池 OR 刀片电池 OR 电池能量密度 OR 电芯 OR 电池热管理 OR 纯电续航 OR 800V OR 高压平台 OR 超充 OR 5C OR 快充 OR 液冷超充 OR 兆瓦级充电 OR 车载光纤 OR 光纤上车 OR 车内光通信 OR 车载光通信 OR 汽车光纤通信 OR 车载高速通信 OR 车内高速互联 OR 轻量化线束 OR 替代铜)
        """,
        "domestic_policy": """
          ()"""
}

# 选择的站点（None = 全部站点）
# 可选值：'cnautonews', 'gasgoo', 'caam', 'cpca', 'inabr',
#         'kr36_travel', 'tencent_auto', 'sina_auto', 'yicai',
#         'cls', 'cnstock'
SELECTED_SITES = None  # None 表示使用全部站点

# 最大爬取文章数
MAX_RESULTS = 300

# 起始日期（默认：昨天）
# 日期筛选模式：
#   "yesterday"     → 只抓取昨天的文章
#   "last_30_days"  → 抓取过去30天内的所有文章
#   "last_week"     → 抓取上周一到上周日的文章（自动计算，无需指定具体日期）
DATE_MODE = "yesterday"

MAX_DATE = None  # 仅 last_week 模式下使用
if DATE_MODE == "last_30_days":
    MIN_DATE = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
elif DATE_MODE == "last_week":
    # 自动计算上周一和上周日
    _today = datetime.now()
    _this_monday = _today - timedelta(days=_today.weekday())
    _last_monday = _this_monday - timedelta(days=7)
    _last_sunday = _this_monday - timedelta(days=1)
    MIN_DATE = _last_monday.strftime("%Y-%m-%d")
    MAX_DATE = _last_sunday.strftime("%Y-%m-%d")
else:
    MIN_DATE = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")  # 昨天

# 是否启用并行爬虫（建议保持 True）
PARALLEL = True

# =====================================================================


def step1_run_crawler() -> int:
    """
    步骤1：运行爬虫，结果保存到 output/ 文件夹

    Returns:
        爬取到的文章总数（0 表示没有新文章）
    """
    # 每次调用时动态 import，避免在项目目录切换前加载模块
    from main_unified_search_v2 import run_unified_search_with_categories

    logger.info("=" * 60)
    logger.info("🕷️  步骤1：启动爬虫...")
    logger.info(f"   关键词分类: {list(KEYWORD_CATEGORIES.keys())}")
    logger.info(f"   站点: {SELECTED_SITES if SELECTED_SITES else '全部'}")
    logger.info(f"   最大数量: {MAX_RESULTS}，起始日期: {MIN_DATE}，日期模式: {DATE_MODE}" + (f"，截止日期: {MAX_DATE}" if MAX_DATE else ""))
    logger.info("=" * 60)

    try:
        results = run_unified_search_with_categories(
            keywords=[],
            max_results=MAX_RESULTS,
            min_date=MIN_DATE,
            keyword_expression=None,
            keyword_categories=KEYWORD_CATEGORIES,
            selected_sites=SELECTED_SITES,
            parallel=PARALLEL,
            date_mode=DATE_MODE,
            max_date=MAX_DATE
        )
    except Exception as e:
        logger.error(f"爬虫运行失败: {e}", exc_info=True)
        raise

    # 统计文章数
    total = 0
    if isinstance(results, dict):
        for category, items in results.items():
            count = len(items)
            logger.info(f"   [{category}] {count} 篇")
            total += count
    elif isinstance(results, list):
        total = len(results)

    logger.info(f"🕷️  爬虫完成，共 {total} 篇文章")
    return total


def step2_get_output_files() -> list:
    """
    步骤2：读取 output 文件夹中所有的 JSON 文件

    Returns:
        JSON 文件的完整路径列表
    """
    output_dir = os.path.join(PROJECT_DIR, "output")
    if not os.path.exists(output_dir):
        logger.warning(f"output 目录不存在: {output_dir}")
        return []

    json_files = [
        os.path.join(output_dir, f)
        for f in os.listdir(output_dir)
        if f.endswith('.json')
    ]
    logger.info(f"📂 output 目录中发现 {len(json_files)} 个 JSON 文件")
    return json_files


async def step3_run_workflow(file_paths: list):
    """
    步骤3：调用工作流（AI总结 → 数据库推送 → 清理文件）

    直接调用 WorkflowManager.process_new_files()，
    不启动文件监控（watchdog），不进入 while True 循环。

    Args:
        file_paths: 要处理的 JSON 文件路径列表
    """
    from workflow_manager import WorkflowManager

    logger.info("=" * 60)
    logger.info("🤖 步骤3：启动 AI 总结 + 数据库推送 + 清理...")
    logger.info("=" * 60)

    manager = WorkflowManager()

    # 验证配置（API Key 等）
    try:
        from config.settings import config
        config.validate()
    except ValueError as e:
        logger.error(f"配置验证失败: {e}")
        logger.error("请检查 .env 文件中的 API Key 配置")
        raise

    # 直接调用处理方法（异步），绕过文件监控
    await manager.process_new_files(file_paths)


def main():
    """主入口"""
    global DATE_MODE, MIN_DATE, MAX_DATE, KEYWORD_CATEGORIES

    # ── 解析命令行参数（可选，向后兼容） ─────────────────────────────
    parser = argparse.ArgumentParser(description='全自动定时调度脚本')
    parser.add_argument('--date-mode', type=str, default=None,
                       choices=['yesterday', 'last_30_days', 'last_week'],
                       help='日期筛选模式（覆盖代码配置中的 DATE_MODE）')
    parser.add_argument('--categories', type=str, nargs='+', default=None,
                       help='指定抓取的分类（覆盖代码配置中的 KEYWORD_CATEGORIES，只保留指定分类）')
    args = parser.parse_args()

    # 如果命令行指定了 --date-mode，覆盖模块级配置
    if args.date_mode:
        DATE_MODE = args.date_mode
        if DATE_MODE == "last_30_days":
            MIN_DATE = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
            MAX_DATE = None
        elif DATE_MODE == "last_week":
            _today = datetime.now()
            _this_monday = _today - timedelta(days=_today.weekday())
            _last_monday = _this_monday - timedelta(days=7)
            _last_sunday = _this_monday - timedelta(days=1)
            MIN_DATE = _last_monday.strftime("%Y-%m-%d")
            MAX_DATE = _last_sunday.strftime("%Y-%m-%d")
            logger.info(f"last_week 模式：上周一={MIN_DATE}，上周日={MAX_DATE}")
        else:
            MIN_DATE = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
            MAX_DATE = None

    # 如果命令行指定了 --categories，只保留指定分类
    if args.categories:
        KEYWORD_CATEGORIES = {k: v for k, v in KEYWORD_CATEGORIES.items() if k in args.categories}
        logger.info(f"已筛选分类: {list(KEYWORD_CATEGORIES.keys())}")

    # 修复 Windows + Python 3.9 下 asyncio 退出时的 "Event loop is closed" 警告
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    start_time = time.time()

    logger.info("╔" + "═" * 58 + "╗")
    logger.info("║   🚀 全自动定时调度任务启动                           ║")
    logger.info(f"║   ⏰ {datetime.now().strftime('%Y-%m-%d %H:%M:%S'):54s}  ║")
    logger.info("╚" + "═" * 58 + "╝")

    # ── 步骤1：爬虫 ──────────────────────────────────────────────────
    try:
        article_count = step1_run_crawler()
    except Exception as e:
        logger.error(f"❌ 爬虫阶段失败，任务中止: {e}")
        return 1

    if article_count == 0:
        logger.info("📭 本次爬取没有新文章，跳过后续处理，任务结束")
        return 0

    # ── 步骤2：读取 output 文件 ──────────────────────────────────────
    # 等待爬虫文件全部写入完成
    time.sleep(3)

    json_files = step2_get_output_files()
    if not json_files:
        logger.info("📭 output 文件夹为空，跳过处理，任务结束")
        return 0

    # ── 步骤3：AI 总结 + 推送 + 清理 ─────────────────────────────────
    try:
        asyncio.run(step3_run_workflow(json_files))
    except Exception as e:
        logger.error(f"❌ 工作流处理失败: {e}", exc_info=True)
        return 1

    # ── 完成 ──────────────────────────────────────────────────────────
    elapsed = time.time() - start_time
    logger.info("╔" + "═" * 58 + "╗")
    logger.info(f"║   ✅ 全自动任务全部完成，耗时 {elapsed:.1f} 秒{' ' * (33 - len(str(int(elapsed))))}║")
    logger.info("╚" + "═" * 58 + "╝")
    return 0


if __name__ == "__main__":
    sys.exit(main())
