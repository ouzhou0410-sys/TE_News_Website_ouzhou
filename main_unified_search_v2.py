# -*- coding: utf-8 -*-
"""
统一多网站关键词检索系统主入口 - 支持自定义选择站点和并行爬取
"""
import logging
import sys
import json
import os
from datetime import datetime
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import argparse

# 确保 output 文件夹存在
OUTPUT_DIR = "output"
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("unified_crawler.log", encoding='utf-8')
    ]
)

from adapters.cnautonews_adapter import CnAutoNewsAdapter
from adapters.gasgoo_adapter import GasgooAdapter
from adapters.caam_adapter import CaamAdapter
from adapters.cpca_adapter import CpcaAdapter
from adapters.inabr_adapter import InabrAdapter
from adapters.kr36_travel_adapter import Kr36TravelAdapter
from adapters.sina_auto_adapter import SinaAutoAdapter
from adapters.yicai_adapter import YicaiAdapter
from adapters.cls_adapter import ClsAdapter
from adapters.cnstock_adapter import CnstockAdapter
from adapters.sohu_auto_adapter import SohuAutoAdapter
from adapters.bigbit_adapter import BigBitAdapter
from adapters.sina_finance_stock_adapter import SinaFinanceStockAdapter
from adapters.sina_finance_stock_adapter import SinaFinanceStockAdapter
from adapters.commodities_adapter import CommoditiesAdapter
from adapters.exchange_adapter import ExchangeAdapter
from adapters.retail_adapter import RetailAdapter
from adapters.domestic_policy_adapter import DomesticPolicyAdapter
from filter.result_merger import ResultMerger
from filter.advanced_keyword_filter import AdvancedKeywordFilter, parse_keyword_expression
from storage.json_storage import JsonStorage
from models.article import Article

logger = logging.getLogger(__name__)

# 定义所有可用的适配器映射
AVAILABLE_ADAPTERS = {
    'cnautonews': {
        'class': CnAutoNewsAdapter,
        'name': '中国汽车网',
        'description': '中国汽车行业新闻'
    },
    'gasgoo': {
        'class': GasgooAdapter,
        'name': '盖世汽车',
        'description': '全球汽车产业资讯'
    },
    'caam': {
        'class': CaamAdapter,
        'name': '中国汽车工业协会',
        'description': '行业协会官方信息'
    },
    'cpca': {
        'class': CpcaAdapter,
        'name': '乘联会',
        'description': '乘用车市场信息'
    },
    'inabr': {
        'class': InabrAdapter,
        'name': 'INABR',
        'description': '汽车商业评论（支持Selenium）',
        'requires_selenium': True
    },
    'kr36_travel': {
        'class': Kr36TravelAdapter,
        'name': 'KR36 Travel',
        'description': '韩国旅游汽车资讯（支持Selenium）',
        'requires_selenium': True
    },
    'sina_auto': {
        'class': SinaAutoAdapter,
        'name': '新浪汽车',
        'description': '新浪汽车新闻栏目（https://auto.sina.com.cn/news/）'
    },
    'yicai': {
        'class': YicaiAdapter,
        'name': '第一财经汽车',
        'description': '第一财经汽车频道（https://www.yicai.com/news/automobile/）'
    },
    'cls': {
        'class': ClsAdapter,
        'name': '财联社深度',
        'description': '财联社深度分析（https://www.cls.cn/depth?id=1005）'
    },
    'cnstock': {
        'class': CnstockAdapter,
        'name': '中国证券网汽车',
        'description': '中国证券网汽车频道（https://www.cnstock.com/channel/10006）',
        'requires_selenium': True
    },
    'sohu_auto': {
        'class': SohuAutoAdapter,
        'name': '搜狐汽车',
        'description': '搜狐汽车新闻（https://auto.sohu.com/qichexinwen.shtml）'
    },
    'bigbit': {
        'class': BigBitAdapter,
        'name': '大比特资讯',
        'description': '大比特行业资讯（https://conn.big-bit.com/news/list-0.html）'
    },
    'sina_finance_stock': {
        'class': SinaFinanceStockAdapter,
        'name': '新浪财经个股资讯',
        'description': '新浪财经个股相关资讯（天海电子、中航光电、电连技术、立讯精密）',
        'requires_config': True  # 需要特殊配置
    },
    'commodities': {
        'class': CommoditiesAdapter,
        'name': '大宗商品价格',
        'description': '黄金、铜、银、铝、石油价格数据（不需要AI总结）',
        'skip_ai_summary': True  # 跳过AI总结，直接推送数据库
    },
    'exchange': {
        'class': ExchangeAdapter,
        'name': '汇率数据',
        'description': 'USD/CNY汇率历史数据（收盘、涨跌幅，不需要AI总结）',
        'skip_ai_summary': True  # 跳过AI总结，直接推送数据库
    },
    'retail': {
        'class': RetailAdapter,
        'name': 'CPCA乘用车零售数据',
        'description': '每周四抓取CPCA车市扫描中的乘用车段落（不需要AI总结）',
        'skip_ai_summary': True  # 跳过AI总结，直接推送数据库
    },
    'domestic_policy': {
        'class': DomesticPolicyAdapter,
        'name': 'CPCA国内政策数据',
        'description': '抓取经济与政策页面中的灰色框内容（不需要AI总结）',
        'skip_ai_summary': True  # 跳过AI总结，直接推送数据库
    }
}


def list_available_sites():
    """列出所有可用的站点"""
    print("\n" + "="*80)
    print("可用的站点列表:")
    print("="*80)
    for key, info in AVAILABLE_ADAPTERS.items():
        selenium_tag = " [需要Selenium]" if info.get('requires_selenium') else ""
        print(f"  {key:20s} - {info['name']:25s}{selenium_tag}")
        print(f"{'':20s}   描述: {info['description']}")
    print("="*80 + "\n")


def crawl_single_site(adapter, site_name: str) -> List:
    """
    爬取单个站点
    
    Args:
        adapter: 站点适配器实例
        site_name: 站点名称
        
    Returns:
        爬取到的文章列表
    """
    logger.info(f"{'='*60}")
    logger.info(f"开始爬取站点: {site_name}")
    logger.info(f"{'='*60}")
    
    # 对于需要Selenium的适配器，添加随机延迟以避免资源竞争
    # Selenium浏览器实例占用大量系统资源（CPU、内存），同时启动多个会导致超时或崩溃
    if hasattr(adapter, 'use_selenium') and adapter.use_selenium:
        import random
        delay = random.uniform(5, 10)  # Selenium适配器延迟5-10秒
        logger.info(f"⚠️ 检测到Selenium适配器（{site_name}），延迟 {delay:.1f} 秒启动以避免资源竞争...")
        time.sleep(delay)
    
    try:
        articles = adapter.run()
        logger.info(f"站点 {site_name} 爬取完成，获取 {len(articles)} 篇文章")
        return articles
    except Exception as e:
        logger.error(f"站点 {site_name} 爬取失败: {e}", exc_info=True)
        return []


def run_unified_search(
    keywords: List[str] = None,  # 不再需要，仅保留兼容性
    max_results: int = 50,  # 默认改为50
    min_date: str = "2026-05-27", 
    keyword_expression: str = None,
    selected_sites: List[str] = None,
    parallel: bool = True,
    date_mode: str = "yesterday",
    max_date: str = None
):
    """
    执行统一检索流程
    
    Args:
        keywords: 已废弃，仅保留兼容性参数
        max_results: 最终输出的最大文章数（默认50）
        min_date: 最小日期限制
        keyword_expression: 高级关键词表达式字符串（必需，支持 AND/OR/NOT 逻辑）
        selected_sites: 选择的站点列表（如 ['cnautonews', 'gasgoo']），None表示全部
        parallel: 是否并行爬取
        
    Returns:
        检索结果列表
    """
    logger.info("=" * 60)
    logger.info(f"启动统一多网站关键词检索系统")
    logger.info(f"关键词: {keywords}")
    logger.info(f"目标数量: {max_results}, 起始日期: {min_date}, 日期模式: {date_mode}" + (f", 截止日期: {max_date}" if max_date else ""))
    logger.info(f"选择的站点: {selected_sites if selected_sites else '全部'}")
    logger.info(f"并行模式: {'是' if parallel else '否'}")
    logger.info("=" * 60)

    # 1. 根据选择初始化站点适配器
    if selected_sites:
        # 验证选择的站点是否有效
        invalid_sites = [s for s in selected_sites if s not in AVAILABLE_ADAPTERS]
        if invalid_sites:
            logger.warning(f"以下站点不存在，将被忽略: {invalid_sites}")
            selected_sites = [s for s in selected_sites if s in AVAILABLE_ADAPTERS]
        
        if not selected_sites:
            logger.error("没有有效的站点被选择！")
            return []
    
    # 构建适配器列表
    adapters_config = []
    sites_to_use = selected_sites if selected_sites else list(AVAILABLE_ADAPTERS.keys())
    
    for site_key in sites_to_use:
        if site_key in AVAILABLE_ADAPTERS:
            adapter_info = AVAILABLE_ADAPTERS[site_key]
            adapter_class = adapter_info['class']
            site_name = adapter_info['name']
            
            # 特殊站点配置：设置固定的max_articles
            if site_key == 'kr36_travel':
                adapter_max_articles = max_results * 3  # KR36: 抓取更多候选文章
                logger.info(f"KR36 Travel: 设置 max_articles={adapter_max_articles}，滚动次数=5")
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, scroll_times=5)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'inabr':
                adapter_max_articles = max_results * 3  # INABR: 抓取更多候选文章
                logger.info(f"INABR: 设置 max_articles={adapter_max_articles}，滚动次数=5")
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, scroll_times=5)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'gasgoo':
                adapter_max_articles = 150  # 盖世汽车: 固定设置为150
                logger.info(f"盖世汽车: 设置 max_articles={adapter_max_articles}（固定值）")
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'cnautonews':
                adapter_max_articles = max_results * 3  # 中国汽车报: 抓取更多候选文章
                logger.info(f"中国汽车报: 设置 max_articles={adapter_max_articles}，最大页数=10")
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, max_pages=10)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'sohu_auto':
                # 搜狐汽车: 不限制文章数量上限，只限制加载7次（7*20=140篇文章）
                logger.info(f"搜狐汽车: 不限制max_articles，加载次数=7")
                adapter = adapter_class([], max_articles=999999, min_date=min_date, max_load_times=7)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'sina_finance_stock':
                # 新浪财经个股资讯: 需要特殊配置股票代码和页数
                logger.info(f"新浪财经个股资讯: 配置4个股票栏目，分别5、5、5、10页")
                stock_configs = {
                    "sz001365": 1,  # 天海电子
                    "sz002179": 1,  # 中航光电
                    "sz300679": 1,  # 电连技术
                    "sz002475": 2,  # 立讯精密
                }
                adapter_max_articles = max_results * 5  # 抓取更多候选文章
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, 
                                       stock_configs=stock_configs)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'commodities':
                # 大宗商品价格: 不需要关键词筛选，直接抓取数据
                logger.info(f"大宗商品价格: 直接抓取，不需要关键词筛选")
                adapter = adapter_class([], max_articles=1, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'exchange':
                # 汇率数据: 不需要关键词筛选，直接抓取数据
                logger.info(f"汇率数据: 直接抓取，不需要关键词筛选")
                adapter = adapter_class([], max_articles=1, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'retail':
                # CPCA零售数据: 不需要关键词筛选，直接抓取数据（内部会判断是否是周四）
                logger.info(f"CPCA零售数据: 直接抓取，不需要关键词筛选（仅周四有效）")
                adapter = adapter_class([], max_articles=1, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            else:
                adapter_max_articles = max_results * 3  # 其他站点抓取更多候选文章
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
    
    logger.info(f"将爬取 {len(adapters_config)} 个站点: {[name for _, name in adapters_config]}")

    all_articles = []
    start_time = time.time()

    # 2. 执行爬取（并行或串行）
    if parallel and len(adapters_config) > 1:
        logger.info(f"\n启动并行爬虫，共 {len(adapters_config)} 个站点")
        
        # 统计需要Selenium的适配器数量
        selenium_count = sum(1 for adapter, _ in adapters_config if hasattr(adapter, 'use_selenium') and adapter.use_selenium)
        if selenium_count > 0:
            logger.info(f"⚠️ 检测到 {selenium_count} 个Selenium适配器，将错开启动以避免资源竞争")
        
        with ThreadPoolExecutor(max_workers=len(adapters_config)) as executor:
            # 提交所有任务
            future_to_site = {
                executor.submit(crawl_single_site, adapter, site_name): site_name
                for adapter, site_name in adapters_config
            }
            
            # 收集结果
            for future in as_completed(future_to_site):
                site_name = future_to_site[future]
                try:
                    articles = future.result()
                    all_articles.extend(articles)
                    logger.info(f"✓ {site_name}: 成功获取 {len(articles)} 篇文章")
                except Exception as e:
                    logger.error(f"✗ {site_name}: 处理结果时出错 - {e}")
    else:
        logger.info(f"\n启动串行爬虫，共 {len(adapters_config)} 个站点")
        for adapter, site_name in adapters_config:
            articles = crawl_single_site(adapter, site_name)
            all_articles.extend(articles)
    
    elapsed_time = time.time() - start_time
    logger.info(f"\n所有站点爬取完成！总耗时: {elapsed_time:.2f} 秒")
    logger.info(f"总共获取: {len(all_articles)} 篇文章（去重前）")

    # 3. 应用高级关键词过滤（必需）
    if not keyword_expression:
        logger.error("必须提供高级关键词表达式（keyword_expression）")
        logger.error("可以通过以下方式提供：")
        logger.error("  1. 命令行: python main_unified_search_v2.py -e \"(工信部 OR 发改委) AND ...\"")
        logger.error("  2. 代码配置: 修改 CODE_KEYWORD_EXPRESSION 变量")
        return []
    
    logger.info("\n" + "="*60)
    logger.info("应用高级关键词过滤器（AND/OR/NOT 逻辑）")
    logger.info("="*60)
    
    # 解析关键词表达式
    config = parse_keyword_expression(keyword_expression)
    advanced_filter = AdvancedKeywordFilter(config)
    
    # 获取 must_have 组数
    total_groups = len(config.get('must_have', []))
    logger.info(f"总共有 {total_groups} 个 AND 条件组")
    
    # 分级过滤：只保留完全匹配所有条件组的文章
    all_filtered_articles = []
    seen_urls = set()  # 用于去重
    
    logger.info(f"\n--- 严格模式：只保留匹配 {total_groups}/{total_groups} 个条件组的文章 ---")
    
    # 为每篇文章计算匹配的组数
    articles_with_scores = []
    for article in all_articles:
        if article.url in seen_urls:
            continue  # 跳过已添加的文章
        
        # 首先检查 NOT 条件（必须排除）
        title = article.title or ""
        content = article.content or ""
        full_text = f"{title} {content}".lower()
        
        excluded = False
        for keyword in config.get('must_not_have', []):
            if keyword.lower() in full_text:
                excluded = True
                break
        
        if excluded:
            continue  # 包含排除词，直接跳过
        
        # 计算匹配的组数
        matched_group_count = 0
        for group in config.get('must_have', []):
            for keyword in group:
                if keyword.lower() in full_text:
                    matched_group_count += 1
                    break  # 该组已匹配，继续下一组
        
        # 只保留完全匹配所有条件组的文章
        if matched_group_count == total_groups:
            articles_with_scores.append((article, matched_group_count))
    
    # 按匹配组数排序（多的在前）
    articles_with_scores.sort(key=lambda x: x[1], reverse=True)
    
    # 添加到结果列表（不限制数量，输出所有符合条件的文章）
    added_count = 0
    for article, score in articles_with_scores:
        if article.url not in seen_urls:
            all_filtered_articles.append(article)
            seen_urls.add(article.url)
            added_count += 1
    
    logger.info(f"此轮新增 {added_count} 篇文章（严格匹配 {total_groups}/{total_groups} 个条件组）")
    
    logger.info(f"\n严格过滤完成: 共 {len(all_filtered_articles)} 篇文章完全匹配（过滤掉 {len(all_articles) - len(all_filtered_articles)} 篇）")
    all_articles = all_filtered_articles

    # 4. 直接输出分级过滤的结果（按匹配度排序）
    logger.info("\n准备输出结果（按匹配度从高到低排序）")
    
    # 为每篇文章计算匹配组数并排序
    final_articles_with_scores = []
    for article in all_articles:
        title = article.title or ""
        content = article.content or ""
        full_text = f"{title} {content}".lower()
        
        # 计算匹配的组数
        matched_group_count = 0
        for group in config.get('must_have', []):
            for keyword in group:
                if keyword.lower() in full_text:
                    matched_group_count += 1
        
        final_articles_with_scores.append((article, matched_group_count))
    
    # 按匹配组数降序排序（高分在前）
    final_articles_with_scores.sort(key=lambda x: x[1], reverse=True)
    
    # 转换为字典格式
    final_results = []
    for article, score in final_articles_with_scores:
        data = article.to_dict()
        data['match_score'] = float(score)  # 使用实际匹配组数作为分数
        data['matched_keywords'] = []  # 不显示具体关键词
        final_results.append(data)
    
    logger.info(f"最终输出 {len(final_results)} 篇经过高级过滤的文章")

    # 5. 输出结果
    # 使用关键词数量和时间戳生成简短文件名，避免 Windows 路径长度限制
    import hashlib
    keyword_hash = hashlib.md5("_".join(keywords).encode('utf-8')).hexdigest()[:8]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 确保 output 目录存在
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 保存 JSON 结果到 output 目录
    json_filename = os.path.join(OUTPUT_DIR, f"search_results_{timestamp}_{keyword_hash}.json")
    try:
        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(final_results, f, ensure_ascii=False, indent=2)
        logger.info(f"成功保存 {len(final_results)} 条 JSON 结果到 {json_filename}")
    except Exception as e:
        logger.error(f"保存 JSON 文件失败: {e}")

    # 保存 TXT 汇总文件到 output 目录
    txt_filename = os.path.join(OUTPUT_DIR, f"检索结果_{timestamp}_{keyword_hash}.txt")
    try:
        with open(txt_filename, 'w', encoding='utf-8') as f:
            f.write("="*80 + "\n")
            f.write("检索结果汇总\n")
            f.write("="*80 + "\n\n")
            
            if keyword_expression:
                # 如果有高级关键词表达式，按匹配度分组展示
                config = parse_keyword_expression(keyword_expression)
                total_groups = len(config.get('must_have', []))
                
                # 为每篇文章计算匹配组数
                articles_with_scores = []
                for item in final_results:
                    article = Article(
                        title=item['title'],
                        content=item.get('content', ''),
                        url=item['url'],
                        source=item['source']
                    )
                    
                    title = article.title or ""
                    content = article.content or ""
                    full_text = f"{title} {content}".lower()
                    
                    # 计算匹配的组数
                    matched_group_count = 0
                    for group in config.get('must_have', []):
                        for keyword in group:
                            if keyword.lower() in full_text:
                                matched_group_count += 1
                                break
                    
                    articles_with_scores.append((item, matched_group_count))
                
                # 按匹配组数排序（多的在前）
                articles_with_scores.sort(key=lambda x: x[1], reverse=True)
                
                # 分组写入
                current_score = None
                for item, score in articles_with_scores:
                    if score != current_score:
                        current_score = score
                        f.write("\n" + "="*80 + "\n")
                        f.write(f"匹配 {score}/{total_groups} 个条件组的文章\n")
                        f.write("="*80 + "\n\n")
                    
                    f.write(f"标题: {item['title']}\n")
                    f.write(f"URL: {item['url']}\n")
                    f.write(f"来源: {item['source']}\n")
                    if item.get('publish_time'):
                        f.write(f"发布时间: {item['publish_time']}\n")
                    f.write(f"匹配度: {score}/{total_groups}\n")
                    if item.get('content'):
                        f.write(f"正文:\n{item['content']}\n")
                    f.write("-"*80 + "\n\n")
            else:
                # 没有高级表达式，直接列出
                for i, item in enumerate(final_results, 1):
                    f.write(f"{i}. {item['title']}\n")
                    f.write(f"   URL: {item['url']}\n")
                    if item.get('publish_time'):
                        f.write(f"   发布时间: {item['publish_time']}\n")
                    if item.get('content'):
                        f.write(f"   正文:\n{item['content']}\n")
                    f.write("\n")
        
        logger.info(f"成功保存网址汇总到 {txt_filename}")
    except Exception as e:
        logger.error(f"保存 TXT 文件失败: {e}")

    return final_results


def run_unified_search_with_categories(
    keywords: List[str] = None,
    max_results: int = 50,
    min_date: str = "2026-05-27",
    keyword_expression: str = None,
    keyword_categories: Dict[str, str] = None,
    selected_sites: List[str] = None,
    parallel: bool = True,
    date_mode: str = "yesterday",
    max_date: str = None
):
    """
    执行统一检索流程（支持多分类独立筛选）
    
    Args:
        keywords: 已废弃，仅保留兼容性参数
        max_results: 最终输出的最大文章数（默认50）
        min_date: 最小日期限制
        keyword_expression: 单个关键词表达式（如果提供，则使用单关键词模式）
        keyword_categories: 多分类关键词配置 {"分类名": "表达式", ...}
        selected_sites: 选择的站点列表，None表示全部
        parallel: 是否并行爬取
        date_mode: 日期筛选模式 "yesterday" 或 "last_30_days"
        
    Returns:
        如果是单关键词模式，返回 list；如果是多分类模式，返回 dict {"分类名": [results], ...}
    """
    # 如果提供了单个关键词表达式，使用原有逻辑
    if keyword_expression:
        return run_unified_search(
            keywords=keywords,
            max_results=max_results,
            min_date=min_date,
            keyword_expression=keyword_expression,
            selected_sites=selected_sites,
            parallel=parallel,
            date_mode=date_mode,
            max_date=max_date
        )
    
    # 多分类模式
    if not keyword_categories:
        logger.error("必须提供 keyword_expression 或 keyword_categories")
        return {}
    
    logger.info("=" * 60)
    logger.info(f"启动多分类检索模式，共 {len(keyword_categories)} 个分类")
    logger.info("=" * 60)
    
    # 1. 先爬取所有站点的文章（不应用关键词筛选）
    logger.info("\n【步骤1】爬取所有站点文章...")
    all_articles = _crawl_all_sites(selected_sites, max_results, min_date, parallel, date_mode, keyword_categories, max_date)
    
    logger.info(f"\n总共获取: {len(all_articles)} 篇文章（去重前）")
    
    # 2. 对每个分类独立进行关键词筛选和输出
    results_by_category = {}
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    for category_name, category_expression in keyword_categories.items():
        logger.info("\n" + "="*80)
        logger.info(f"【步骤2】处理分类: {category_name}")
        logger.info("="*80)
        
        # 特殊处理：commodities、exchange、retail 和 domestic_policy 分类不需要关键词筛选，直接输出原始数据
        if category_name in ['commodities', 'exchange', 'retail', 'domestic_policy']:
            logger.info(f"检测到 {category_name} 分类，跳过关键词筛选，直接输出原始数据")
            
            # 从 all_articles 中筛选出该分类的数据
            # 这些适配器返回的是字典列表，不是 Article 对象
            category_results = []
            for item in all_articles:
                if isinstance(item, dict) and item.get('source') == category_name:
                    category_results.append(item)
            
            logger.info(f"分类 '{category_name}' 数据量: {len(category_results)} 条")
            
            # 如果返回空数组，打印提示
            if len(category_results) == 0:
                print(f"\n⚠️  [{category_name}] 今日无数据（返回空数组）")
                if category_name == 'retail':
                    print(f"   原因：RetailAdapter 未获取到数据（可能日期无对应文章或页面结构变化）")
                elif category_name == 'domestic_policy':
                    print(f"   原因：DomesticPolicyAdapter 未获取到数据（可能日期无对应文章或页面结构变化）")
                elif category_name == 'commodities':
                    print(f"   原因：CommoditiesAdapter 未获取到数据")
                elif category_name == 'exchange':
                    print(f"   原因：ExchangeAdapter 未获取到数据")
            
            results_by_category[category_name] = category_results
            
            # 直接保存结果，不需要关键词筛选
            _save_direct_data_results(category_name, category_results, timestamp)
            continue
        
        # 对其他分类进行关键词筛选
        filtered_articles = _filter_articles_by_expression(all_articles, category_expression)
        
        logger.info(f"分类 '{category_name}' 筛选后: {len(filtered_articles)} 篇文章")
        
        # 转换为字典格式
        category_results = []
        for article in filtered_articles:
            data = article.to_dict()
            data['match_score'] = 1.0  # 简单标记为匹配
            category_results.append(data)
        
        results_by_category[category_name] = category_results
        
        # 输出该分类的结果到独立文件
        _save_category_results(category_name, category_results, timestamp)
    
    return results_by_category


def _crawl_all_sites(selected_sites, max_results, min_date, parallel, date_mode="yesterday", keyword_categories=None, max_date=None):
    """
    爬取所有站点的文章（内部辅助函数）
    
    Args:
        selected_sites: 选择的站点列表
        max_results: 最大结果数
        min_date: 最小日期
        parallel: 是否并行
        date_mode: 日期模式
        keyword_categories: 多分类配置，用于判断是否需要爬取 commodities/exchange/retail
    """
    if selected_sites:
        invalid_sites = [s for s in selected_sites if s not in AVAILABLE_ADAPTERS]
        if invalid_sites:
            logger.warning(f"以下站点不存在，将被忽略: {invalid_sites}")
            selected_sites = [s for s in selected_sites if s in AVAILABLE_ADAPTERS]
        
        if not selected_sites:
            logger.error("没有有效的站点被选择！")
            return []
    
    adapters_config = []
    sites_to_use = selected_sites if selected_sites else list(AVAILABLE_ADAPTERS.keys())
    
    for site_key in sites_to_use:
        if site_key in AVAILABLE_ADAPTERS:
            adapter_info = AVAILABLE_ADAPTERS[site_key]
            adapter_class = adapter_info['class']
            site_name = adapter_info['name']
            
            if site_key == 'tencent_auto':
                adapter_max_articles = max_results * 3
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, scroll_times=10)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'kr36_travel':
                adapter_max_articles = max_results * 3
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, scroll_times=5)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'inabr':
                adapter_max_articles = max_results * 3
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, scroll_times=5)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'gasgoo':
                adapter_max_articles = 150
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'cnautonews':
                adapter_max_articles = max_results * 3
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, max_pages=10)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'sohu_auto':
                # 搜狐汽车: 不限制文章数量上限，只限制加载7次（7*20=140篇文章）
                logger.info(f"搜狐汽车: 不限制max_articles，加载次数=7")
                adapter = adapter_class([], max_articles=999999, min_date=min_date, max_load_times=7)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'sina_finance_stock':
                # 新浪财经个股资讯: 需要特殊配置股票代码和页数
                logger.info(f"新浪财经个股资讯: 配置4个股票栏目，分别5、5、5、10页")
                stock_configs = {
                    "sz001365": 3,  # 天海电子
                    "sz002179": 3,  # 中航光电
                    "sz300679": 3,  # 电连技术
                    "sz002475": 5, # 立讯精密
                }
                adapter_max_articles = max_results * 5  # 抓取更多候选文章
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date, 
                                       stock_configs=stock_configs)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
            elif site_key == 'commodities':
                # 大宗商品价格: 只有当 keyword_categories 中包含 'commodities' 时才爬取
                if keyword_categories and 'commodities' in keyword_categories:
                    logger.info(f"大宗商品价格: 检测到 keyword_categories 中包含 'commodities'，开始抓取")
                    adapter = adapter_class([], max_articles=1, min_date=min_date)
                    adapter.date_mode = date_mode
                    adapters_config.append((adapter, site_name))
                else:
                    logger.info(f"大宗商品价格: keyword_categories 中未包含 'commodities'，跳过抓取")
            elif site_key == 'exchange':
                # 汇率数据: 只有当 keyword_categories 中包含 'exchange' 时才爬取
                if keyword_categories and 'exchange' in keyword_categories:
                    logger.info(f"汇率数据: 检测到 keyword_categories 中包含 'exchange'，开始抓取")
                    adapter = adapter_class([], max_articles=1, min_date=min_date)
                    adapter.date_mode = date_mode
                    adapters_config.append((adapter, site_name))
                else:
                    logger.info(f"汇率数据: keyword_categories 中未包含 'exchange'，跳过抓取")
            elif site_key == 'retail':
                # CPCA零售数据: 只有当 keyword_categories 中包含 'retail' 时才爬取
                if keyword_categories and 'retail' in keyword_categories:
                    logger.info(f"CPCA零售数据: 检测到 keyword_categories 中包含 'retail'，开始抓取（基于日期验证）")
                    adapter = adapter_class([], max_articles=1, min_date=min_date)
                    adapter.date_mode = date_mode
                    adapters_config.append((adapter, site_name))
                else:
                    logger.info(f"CPCA零售数据: keyword_categories 中未包含 'retail'，跳过抓取")
            elif site_key == 'domestic_policy':
                # CPCA国内政策数据: 只有当 keyword_categories 中包含 'domestic_policy' 时才爬取
                if keyword_categories and 'domestic_policy' in keyword_categories:
                    logger.info(f"CPCA国内政策数据: 检测到 keyword_categories 中包含 'domestic_policy'，开始抓取（基于日期验证）")
                    adapter = adapter_class([], max_articles=1, min_date=min_date)
                    adapter.date_mode = date_mode
                    adapters_config.append((adapter, site_name))
                else:
                    logger.info(f"CPCA国内政策数据: keyword_categories 中未包含 'domestic_policy'，跳过抓取")
            else:
                adapter_max_articles = max_results * 3
                adapter = adapter_class([], max_articles=adapter_max_articles, min_date=min_date)
                adapter.date_mode = date_mode
                if max_date:
                    adapter.max_date = max_date
                adapters_config.append((adapter, site_name))
    
    logger.info(f"将爬取 {len(adapters_config)} 个站点: {[name for _, name in adapters_config]}")
    
    all_articles = []
    start_time = time.time()
    
    if parallel and len(adapters_config) > 1:
        logger.info(f"\n启动并行爬虫，共 {len(adapters_config)} 个站点")
        selenium_count = sum(1 for adapter, _ in adapters_config if hasattr(adapter, 'use_selenium') and adapter.use_selenium)
        if selenium_count > 0:
            logger.info(f"⚠️ 检测到 {selenium_count} 个Selenium适配器，将错开启动以避免资源竞争")
        
        with ThreadPoolExecutor(max_workers=len(adapters_config)) as executor:
            future_to_site = {
                executor.submit(crawl_single_site, adapter, site_name): site_name
                for adapter, site_name in adapters_config
            }
            
            for future in as_completed(future_to_site):
                site_name = future_to_site[future]
                try:
                    articles = future.result()
                    all_articles.extend(articles)
                    logger.info(f"✓ {site_name}: 成功获取 {len(articles)} 篇文章")
                except Exception as e:
                    logger.error(f"✗ {site_name}: 处理结果时出错 - {e}")
    else:
        logger.info(f"\n启动串行爬虫，共 {len(adapters_config)} 个站点")
        for adapter, site_name in adapters_config:
            articles = crawl_single_site(adapter, site_name)
            all_articles.extend(articles)
    
    elapsed_time = time.time() - start_time
    logger.info(f"\n所有站点爬取完成！总耗时: {elapsed_time:.2f} 秒")
    
    return all_articles


def _filter_articles_by_expression(all_articles, keyword_expression):
    """根据关键词表达式筛选文章（内部辅助函数）"""
    config = parse_keyword_expression(keyword_expression)
    advanced_filter = AdvancedKeywordFilter(config)
    
    total_groups = len(config.get('must_have', []))
    logger.info(f"总共有 {total_groups} 个 AND 条件组")
    
    # 过滤掉非 Article 对象（如 commodities 的字典数据）
    article_objects = [item for item in all_articles if hasattr(item, 'url')]
    logger.info(f"从 {len(all_articles)} 条数据中筛选出 {len(article_objects)} 篇 Article 对象进行关键词匹配")
    
    filtered_articles = []
    seen_urls = set()
    
    for article in article_objects:
        if article.url in seen_urls:
            continue
        
        title = article.title or ""
        content = article.content or ""
        full_text = f"{title} {content}".lower()
        
        # 检查 NOT 条件
        excluded = False
        for keyword in config.get('must_not_have', []):
            if keyword.lower() in full_text:
                excluded = True
                break
        
        if excluded:
            continue
        
        # 计算匹配的组数
        matched_group_count = 0
        for group in config.get('must_have', []):
            for keyword in group:
                if keyword.lower() in full_text:
                    matched_group_count += 1
                    break
        
        # 只保留完全匹配所有条件组的文章
        if matched_group_count == total_groups:
            filtered_articles.append(article)
            seen_urls.add(article.url)
    
    logger.info(f"严格过滤完成: {len(filtered_articles)} 篇文章完全匹配（{total_groups}/{total_groups} 个条件组）")
    
    return filtered_articles


def _save_category_results(category_name, category_results, timestamp):
    """保存分类结果到独立JSON文件（内部辅助函数）"""
    import hashlib
    import re
    category_hash = hashlib.md5(category_name.encode('utf-8')).hexdigest()[:8]
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 清理分类名中的非法文件名字符（Windows不允许: < > : " / \ | ? *）
    safe_category_name = re.sub(r'[<>:"/\\|?*]', '_', category_name)
    
    # 生成文件名：分类名_时间戳.json
    json_filename = os.path.join(OUTPUT_DIR, f"{safe_category_name}_{timestamp}.json")
    
    try:
        # 构建JSON数据结构
        output_data = {
            "分类": category_name,
            "时间": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "文章数量": len(category_results),
            "文章列表": []
        }
        
        # 添加每篇文章的详细信息
        for i, item in enumerate(category_results, 1):
            article_data = {
                "序号": i,
                "标题": item['title'],
                "URL": item['url'],
                "来源": item['source'],
                "发布时间": item.get('publish_time', ''),
                "正文": item.get('content', '')
            }
            output_data["文章列表"].append(article_data)
        
        # 保存为JSON文件
        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"✓ 分类 '{category_name}' 结果已保存到: {json_filename}")
    except Exception as e:
        logger.error(f"保存分类 '{category_name}' 结果失败: {e}")


def _save_direct_data_results(category_name, category_results, timestamp):
    """
    保存直接数据（如commodities、exchange）到JSON文件（特殊格式）
    
    Args:
        category_name: 分类名称（commodities或exchange）
        category_results: 数据列表
        timestamp: 时间戳
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 生成文件名：分类名_时间戳.json
    json_filename = os.path.join(OUTPUT_DIR, f"{category_name}_{timestamp}.json")
    
    try:
        # 移除 source 字段，保持输出格式简洁
        output_data = []
        for item in category_results:
            clean_item = {k: v for k, v in item.items() if k != 'source'}
            output_data.append(clean_item)
        
        # 直接输出原始数据，保持指定格式
        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"✓ {category_name} 数据已保存到: {json_filename}")
        logger.info(f"  数据内容: {output_data}")
    except Exception as e:
        logger.error(f"保存{category_name}数据失败: {e}")


def _save_commodities_results(category_name, category_results, timestamp):
    """
    保存大宗商品价格数据到JSON文件（特殊格式）
    
    Args:
        category_name: 分类名称（commodities）
        category_results: 价格数据列表
        timestamp: 时间戳
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 生成文件名：commodities_时间戳.json
    json_filename = os.path.join(OUTPUT_DIR, f"{category_name}_{timestamp}.json")
    
    try:
        # 移除 source 字段，保持输出格式简洁
        output_data = []
        for item in category_results:
            clean_item = {k: v for k, v in item.items() if k != 'source'}
            output_data.append(clean_item)
        
        # 直接输出原始数据，保持指定格式
        with open(json_filename, 'w', encoding='utf-8') as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"✓ 大宗商品价格数据已保存到: {json_filename}")
        logger.info(f"  数据内容: {output_data}")
    except Exception as e:
        logger.error(f"保存大宗商品价格数据失败: {e}")


def main():
    """主函数 - 支持命令行参数和代码配置"""
    # ========== 代码配置区域（可以直接在这里修改） ==========
    
    # 1. 多分类关键词配置（每个分类独立筛选，互不影响）
    # 格式：{"分类名称": "关键词表达式", ...}
    # 注意：retail/exchange/commodities 等直接数据类不在此配置，它们通过 adapter 直接抓取
    CODE_KEYWORD_CATEGORIES = {
                "tier1": """
    (比亚迪 OR 吉利 OR 奇瑞 OR 长城 OR 长安 OR 上汽 OR 小鹏 OR 理想 OR 小米 OR 零跑 OR 广汽 OR 鸿蒙智行 OR 问界 OR 智界 OR 享界 OR 尊界 OR 尚界 OR 奕境 OR 启境 OR 蔚来 OR 五菱 OR 大众 OR 特斯拉 OR 丰田 OR 日产 OR 通用 OR 宝马 OR 奥迪 OR 奔驰 OR 本田 OR 沃尔沃 OR 福特 OR 捷豹路虎 OR 博世 OR Bosch OR ZF OR 采埃孚 OR 耐世特 OR 格陆博 OR 中鼎股份 OR Continental OR 大陆 OR AUMOVIO OR 欧摩威 OR 弗迪科技 OR 伯特利 OR 拓普 OR 保隆 OR 孔辉 OR 京西智行 OR 科博达 OR 舜宇 OR 联创电子 OR 欧菲光 OR 丘钛科技 OR 德赛西威 OR 经纬恒润 OR 华为 OR 大疆车载 OR DJI OR 纵目科技 OR 禾赛科技 OR 速腾聚创 OR 图达通 OR 镭神智能 OR 探维科技 OR 大疆览沃 OR 北醒 OR 森思泰克 OR 行易道 OR 华域汽车 OR 福瑞泰克 OR Versigent OR 维智捷 OR 沪光股份 OR 豪达 OR 双飞 OR 莱尼 OR 民康 OR 得润电子 OR 永鼎 OR 长春捷翼 OR 昆山沪光 OR 宁德时代 OR 弗迪电池 OR 中创新航 OR 国轩高科 OR 亿纬锂能 OR 蜂巢能源 OR 欣旺达 OR 弗迪动力 OR 汇川联合动力 OR 麦格纳 OR Magna OR 法雷奥 OR Valeo OR Mobileye OR 电装 OR Denso OR 海拉 OR 弗吉亚 OR 矢崎 OR Yazaki OR 李尔 OR Nidec OR 尼得科 OR 华为车BU OR 华为乾崑 OR Momenta OR 轻舟智航 OR 元戎启行 OR 毫末智行 OR 卓驭科技 OR 知行科技 OR 宏景智驾 OR 智驾科技 OR MAXIEYE OR 佑驾创新 OR MINIEYE OR 易航智能 OR 中科创达 OR 东软睿驰 OR 地平线 OR "Horizon Robotics" OR 华为海思 OR 昇腾 OR 黑芝麻智能 OR 芯驰科技 OR SemiDrive)
    AND 
    (出海 OR 出口 OR 海外销售 OR 海外市场 OR 海外交付 OR 海外上市 OR 海外渠道 OR 海外经销商 OR 海外订单 OR 海外销量 OR 买厂 OR 建厂 OR 扩产 OR 投产 OR 新工厂 OR 生产基地 OR 海外工厂 OR 海外布局 OR 海外研发中心 OR 海外销售网络 OR 本地化生产 OR 本地化供应链 OR KD工厂 OR CKD OR SKD OR 海外子公司 OR 战略合作 OR 合作协议 OR 联合开发 OR 联合研发 OR 技术合作 OR 供应合作 OR 平台合作 OR 生态合作 OR 投资 OR 增资 OR 参股 OR 买股权 OR 收购 OR 并购 OR 股权转让 OR 资产收购 OR 控股 OR 入股 OR 出售资产 OR 剥离 OR 重组 OR 整合 OR 新车发布 OR 产品规划 OR 召回 OR 停产 OR 裁员 OR 亏损 OR 处罚 OR 诉讼 OR 调查 OR 事故 OR 质量问题 OR 供应中断 OR 管理层变动 OR 破产 OR 关厂 OR 新品发布 OR 新产品发布 OR 技术发布 OR 解决方案发布 OR 平台发布 OR 产品升级 OR 技术升级 OR 下一代产品 OR 新一代系统 OR 首发 OR 亮相 OR 发布会 OR 量产 OR 实现量产 OR 批量供货 OR 批量交付 OR 获得定点 OR 项目定点 OR 客户定点 OR 平台定点 OR 进入供应链 OR 配套 OR 搭载 OR 装车 OR 首搭 OR 上车 OR 应用于新车型 OR 供应某车型)
    """
    }
    
    # 2. 选择的站点（设为 None 则使用全部站点）
    CODE_SELECTED_SITES = None  # 使用全部站点进行并行测试
    
    # 3. 其他配置
    CODE_MAX_RESULTS = 300  # 最终输出300篇文章
    
    # 4. 日期筛选模式（切换这里即可）
    #   "yesterday"     → 只抓取 min_date 当天的文章（精确匹配，默认昨天）
    #   "last_30_days"  → 抓取过去30天内的所有文章
    #   "last_week"     → 抓取上周一到上周日的文章（自动计算，无需指定具体日期）
    CODE_DATE_MODE = "yesterday"
    
    from datetime import datetime, timedelta
    CODE_MAX_DATE = None  # 仅 last_week 模式下使用
    if CODE_DATE_MODE == "last_30_days":
        CODE_MIN_DATE = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")  # 30天前
    elif CODE_DATE_MODE == "last_week":
        # 自动计算上周一和上周日的日期
        today = datetime.now()
        this_monday = today - timedelta(days=today.weekday())  # 本周一
        last_monday = this_monday - timedelta(days=7)          # 上周一
        last_sunday = this_monday - timedelta(days=1)          # 上周日
        CODE_MIN_DATE = last_monday.strftime("%Y-%m-%d")
        CODE_MAX_DATE = last_sunday.strftime("%Y-%m-%d")
        logger.info(f"last_week 模式：上周一={CODE_MIN_DATE}，上周日={CODE_MAX_DATE}")
    else:
        CODE_MIN_DATE = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")  # 昨天
    
    CODE_PARALLEL = True  # 启用并行模式，测试Selenium是否会冲突
    
    # ======================================================
    
    parser = argparse.ArgumentParser(
        description='统一多网站关键词检索系统（支持多分类独立筛选）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 使用代码中配置的多分类关键词
  python main_unified_search_v2.py
  
  # 指定单个关键词表达式（不使用多分类）
  python main_unified_search_v2.py -e "(工信部 OR 发改委) AND (发布 OR 通知) AND (新能源汽车)"
  
  # 指定站点和最大结果数
  python main_unified_search_v2.py --sites cnautonews gasgoo --max-results 30
  
  # 串行模式爬取
  python main_unified_search_v2.py --sites caam --no-parallel
  
  # 设置最小日期
  python main_unified_search_v2.py --min-date 2026-04-01
        """
    )
    
    parser.add_argument('--expression', '-e', type=str, default=None,
                       help='单个关键词表达式（如果提供，将忽略多分类配置）')
    parser.add_argument('--sites', '-s', type=str, nargs='+',
                       help='选择的站点（默认全部）')
    parser.add_argument('--max-results', '-m', type=int, default=None,
                       help='最大结果数量（默认50）')
    parser.add_argument('--min-date', '-d', type=str, default=None,
                       help='最小日期 YYYY-MM-DD（默认昨天）')
    parser.add_argument('--no-parallel', action='store_true',
                       help='禁用并行爬取，使用串行模式')
    parser.add_argument('--date-mode', type=str, default=None,
                       choices=['yesterday', 'last_30_days', 'last_week'],
                       help='日期筛选模式: yesterday(精确匹配昨天) | last_30_days(过去30天) | last_week(上周一到上周日)')
    
    args = parser.parse_args()
    
    # 优先使用命令行参数，否则使用代码配置
    selected_sites = args.sites if hasattr(args, 'sites') and args.sites else CODE_SELECTED_SITES
    max_results = args.max_results if hasattr(args, 'max_results') and args.max_results is not None else CODE_MAX_RESULTS
    
    # 如果用户指定了 --min-date 但没有指定 --date-mode，自动切换为 last_30_days 模式
    if args.min_date and not args.date_mode:
        date_mode = "last_30_days"
        logger.info(f"检测到自定义日期参数，自动切换到 last_30_days 模式")
    else:
        date_mode = args.date_mode if hasattr(args, 'date_mode') and args.date_mode else CODE_DATE_MODE
    
    # 根据最终的 date_mode 重新计算 min_date 和 max_date
    max_date = None
    if args.min_date:
        min_date = args.min_date
    elif date_mode == "last_30_days":
        min_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    elif date_mode == "last_week":
        today = datetime.now()
        this_monday = today - timedelta(days=today.weekday())
        last_monday = this_monday - timedelta(days=7)
        last_sunday = this_monday - timedelta(days=1)
        min_date = last_monday.strftime("%Y-%m-%d")
        max_date = last_sunday.strftime("%Y-%m-%d")
        logger.info(f"last_week 模式：上周一={min_date}，上周日={max_date}")
    else:
        min_date = CODE_MIN_DATE
        max_date = CODE_MAX_DATE
    parallel = not args.no_parallel if hasattr(args, 'no_parallel') and args.no_parallel else CODE_PARALLEL
    
    # 判断使用单关键词还是多分类
    if args.expression:
        # 使用命令行提供的单个关键词表达式
        keyword_expression = args.expression
        selected_categories = None
        logger.info("使用单个关键词表达式模式")
    else:
        # 使用多分类配置
        keyword_expression = None
        selected_categories = CODE_KEYWORD_CATEGORIES
        logger.info(f"使用多分类模式，共 {len(selected_categories)} 个分类: {list(selected_categories.keys())}")
    
    # 执行检索
    results = run_unified_search_with_categories(
        keywords=[],  # 已废弃，传空列表
        max_results=max_results,
        min_date=min_date,
        keyword_expression=keyword_expression,
        keyword_categories=selected_categories,
        selected_sites=selected_sites,
        parallel=parallel,
        date_mode=date_mode,
        max_date=max_date
    )
    
    print(f"\n检索完成！")
    if isinstance(results, dict):
        # 多分类模式
        for category_name, category_results in results.items():
            print(f"  [{category_name}] 找到 {len(category_results)} 篇相关文章")
        total = sum(len(r) for r in results.values())
        print(f"  [总计] {total} 篇文章")
    elif isinstance(results, list):
        # 单关键词模式
        print(f"共找到 {len(results)} 篇相关文章。")
        if results:
            print("前 3 篇高分文章预览：")
            for i, r in enumerate(results[:3]):
                print(f"{i+1}. [{r['match_score']:.1f}] {r['title']} (来源: {r['source']})")


if __name__ == "__main__":
    main()
