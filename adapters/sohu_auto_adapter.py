"""
搜狐汽车站点适配器
针对 https://auto.sohu.com/qichexinwen.shtml 的爬取
使用API接口加载文章列表，支持分页加载
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import json
import re

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class SohuAutoAdapter(BaseSiteAdapter):
    """搜狐汽车站点适配器"""

    @property
    def site_name(self) -> str:
        return "sohu_auto"

    def __init__(self, keywords: List[str], max_articles: int = 999999, min_date: str = "2026-05-27", max_load_times: int = 7):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "https://auto.sohu.com"
        self.api_url = "https://portal.auto.sohu.com/article/pc/news"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.max_load_times = max_load_times  # 最大加载次数（固定为7次）

    def fetch_article_list(self) -> List[Article]:
        """从搜狐汽车API抓取文章列表"""
        articles = []
        logger.info(f"开始从搜狐汽车 API 抓取文章列表，最大加载次数：{self.max_load_times}")
                
        # 解析目标日期
        target_date = None
        if self.min_date:
            try:
                target_date = datetime.strptime(self.min_date, "%Y-%m-%d").date()
                logger.info(f"日期过滤已启用：目标日期={self.min_date}, 模式={self.date_mode}")
            except Exception as e:
                logger.warning(f"无法解析 min_date: {e}")
                
        try:
            last_score = ""  # 初始游标为空
            page_size = 20   # 每次加载的文章数量
            
            for load_count in range(self.max_load_times):
                logger.info(f"第 {load_count + 1} 次加载文章列表")
                
                # 构造请求参数
                params = {
                    'page_size': page_size,
                    'last_score': last_score
                }
                
                # 发送请求
                resp = self.session.get(self.api_url, params=params, timeout=30)
                
                if resp.status_code != 200:
                    logger.error(f"请求失败，状态码: {resp.status_code}")
                    break
                
                # 解析JSON响应
                data = resp.json()
                
                # 检查响应是否为列表
                if not isinstance(data, list):
                    logger.warning("响应数据格式不正确")
                    break
                
                # 直接使用响应列表作为文章列表
                article_list = data
                if not article_list:
                    logger.info("没有更多文章了")
                    break
                
                # 解析文章并进行日期预过滤
                new_articles = []
                passed_date_filter = 0
                failed_date_filter = 0
                has_newer_articles = False  # 是否有比目标日期更新的文章
                has_older_articles = False  # 是否有比目标日期更旧的文章
                for item in article_list:
                    try:
                        title = item.get('title', '')
                        article_id = item.get('article_id', '')
                        mp_article_id = item.get('mp_article_id', '')
                        mp_author_id = item.get('mp_author_id', '')
                        publish_time = item.get('post_time', '')
                                        
                        if not title or not mp_article_id:
                            continue
                                        
                        # 日期预过滤：在列表阶段就检查日期
                        if target_date and publish_time:
                            try:
                                # 解析发布时间（支持多种格式，包括 ISO 8601）
                                pub_date = None
                                
                                # 先尝试 ISO 8601 格式：2026-06-03T18:20:26.000+08:00
                                if 'T' in publish_time:
                                    try:
                                        # 去掉时区部分（+08:00）和毫秒
                                        dt_str = publish_time.split('.')[0]  # 2026-06-03T18:20:26
                                        pub_date = datetime.strptime(dt_str, "%Y-%m-%dT%H:%M:%S").date()
                                    except ValueError:
                                        pass
                                
                                # 如果 ISO 格式失败，尝试其他格式
                                if not pub_date:
                                    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]:
                                        try:
                                            pub_date = datetime.strptime(publish_time.strip(), fmt).date()
                                            break
                                        except ValueError:
                                            continue
                                                
                                if pub_date:
                                    # 根据 date_mode 进行过滤
                                    if self.date_mode == "last_30_days":
                                        # 范围模式：保留 >= min_date 的文章
                                        if pub_date < target_date:
                                            failed_date_filter += 1
                                            has_older_articles = True
                                            continue
                                    else:
                                        # 精确模式（yesterday）：只保留 min_date 当天的文章
                                        if pub_date != target_date:
                                            failed_date_filter += 1
                                            if pub_date > target_date:
                                                has_newer_articles = True
                                            else:
                                                has_older_articles = True
                                            continue
                                    passed_date_filter += 1
                                else:
                                    # 无法解析日期，保留文章（后续详情阶段会再次检查）
                                    passed_date_filter += 1
                            except Exception as e:
                                logger.debug(f"日期预过滤出错：{e}")
                                passed_date_filter += 1
                        else:
                            # 没有启用日期过滤，全部保留
                            passed_date_filter += 1
                                        
                        # 构建完整 URL - 搜狐汽车文章 URL 格式：https://www.sohu.com/a/{mp_article_id}_{mp_author_id}
                        full_url = f"https://www.sohu.com/a/{mp_article_id}"
                        if mp_author_id:
                            full_url = f"https://www.sohu.com/a/{mp_article_id}_{mp_author_id}"
                                        
                        # 去重检查
                        if any(a.url == full_url for a in articles):
                            continue
                                        
                        article = Article(
                            title=title[:200],
                            publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                            url=full_url,
                            category="汽车",
                            source="搜狐汽车"
                        )
                        new_articles.append(article)
                    except Exception as e:
                        logger.warning(f"解析单篇文章失败：{e}")
                        continue
                                
                articles.extend(new_articles)
                logger.info(f"第 {load_count + 1} 次加载获取 {len(new_articles)} 篇文章，总计 {len(articles)} 篇（通过日期过滤：{passed_date_filter}, 被过滤：{failed_date_filter}, 更新文章：{has_newer_articles}, 更旧文章：{has_older_articles}）")
                                
                # 智能停止：只有当本批次出现了比目标日期更旧的文章时才停止
                # 因为文章按时间倒序排列，一旦出现更旧文章，后续都会更旧
                if target_date and has_older_articles and len(new_articles) == 0:
                    logger.info(f"已翻到比目标日期更旧的文章，停止加载更多")
                    break
                
                # 更新游标 - 使用最后一篇文章的score作为last_score
                if article_list:
                    last_score = article_list[-1].get('score', '')
                    if not last_score:
                        logger.info("没有更多游标了")
                        break
                
                # 随机延迟，避免请求过快
                time.sleep(1.5)
            
            logger.info(f"成功获取 {len(articles)} 篇候选文章（已应用日期预过滤）")
            
        except Exception as e:
            logger.error(f"抓取搜狐汽车文章列表失败: {e}", exc_info=True)
        
        return articles

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        """获取文章详情内容 - 搜狐汽车正文在HTML中直接提供"""
        try:
            resp = self.session.get(article.url, timeout=15)
            resp.encoding = 'utf-8'
            
            if resp.status_code != 200:
                logger.warning(f"获取文章详情失败，状态码: {resp.status_code}, URL: {article.url}")
                return None
            
            html_content = resp.text
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 方案1：从HTML结构中直接提取正文（获取完整内容）
            content_detail = soup.find('div', class_='content-main-detail')
            
            if content_detail:
                # 尝试先找到body标签内的内容
                body_tag = content_detail.find('body')
                if body_tag:
                    # 在body内查找所有p标签
                    paragraphs = body_tag.find_all('p')
                else:
                    # 如果找不到body，直接在content_detail中查找
                    paragraphs = content_detail.find_all('p')
                
                if paragraphs:
                    # 提取每个p标签的纯文本内容
                    text_parts = []
                    for p in paragraphs:
                        text = p.get_text(strip=True)
                        if text:
                            text_parts.append(text)
                    
                    article.content = '\n'.join(text_parts)
                    
                    # 检查内容是否有效（排除视频文章和过短内容）
                    if article.content and len(article.content) > 100:
                        # 提取发布时间
                        time_span = soup.find('span', class_='content-main-desc--time')
                        if time_span:
                            article.publish_time = time_span.get_text(strip=True)
                        
                        logger.info(f"成功从HTML提取正文，长度: {len(article.content)} 字符")
                        return article
                    else:
                        logger.debug(f"HTML提取的正文过短: {len(article.content) if article.content else 0} 字符（可能是视频文章）")
                else:
                    logger.debug("HTML中未找到<p>标签")
            
            # 方案2：备选方案 - 尝试从JSON-LD中提取正文（只有摘要）
            json_ld_match = re.search(r'<script type="application/ld\+json">(.*?)</script>', html_content, re.DOTALL)
            if json_ld_match:
                try:
                    json_data = json.loads(json_ld_match.group(1))
                    if isinstance(json_data, dict) and 'articleBody' in json_data:
                        body = json_data['articleBody']
                        # 检查正文是否有效（非空且长度合理）
                        if body and len(body) > 100:
                            article.content = body
                            # 提取发布时间
                            if 'datePublished' in json_data:
                                article.publish_time = json_data['datePublished'].replace('T', ' ').split('.')[0]
                            logger.info(f"成功从JSON-LD提取正文，长度: {len(body)} 字符")
                            return article
                        else:
                            logger.debug(f"JSON-LD articleBody过短或为空: {len(body) if body else 0} 字符")
                    elif isinstance(json_data, dict) and '@graph' in json_data:
                        # 处理@graph格式
                        for item in json_data.get('@graph', []):
                            if isinstance(item, dict) and 'articleBody' in item:
                                body = item['articleBody']
                                # 检查正文是否有效
                                if body and len(body) > 100:
                                    article.content = body
                                    if 'datePublished' in item:
                                        article.publish_time = item['datePublished'].replace('T', ' ').split('.')[0]
                                    logger.info(f"成功从JSON-LD @graph提取正文，长度: {len(body)} 字符")
                                    return article
                                else:
                                    logger.debug(f"JSON-LD @graph articleBody过短或为空: {len(body) if body else 0} 字符")
                                    break
                except Exception as e:
                    logger.debug(f"JSON-LD解析失败: {e}")
            
            # 方案3：如果上述方法都失败，尝试查找其他容器
            content_selectors = [
                ('article', {}),
                ('div', {'class': 'article'}),
                ('div', {'id': 'articleContent'}),
                ('div', {'class': 'article-content'}),
            ]
            
            for tag, attrs in content_selectors:
                if attrs:
                    content_div = soup.find(tag, attrs=attrs)
                else:
                    content_div = soup.find(tag)
                
                if content_div:
                    paragraphs = content_div.find_all('p')
                    if paragraphs:
                        article.content = '\n'.join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])
                    else:
                        article.content = content_div.get_text(separator='\n', strip=True)
                    
                    return article if article.content and len(article.content) > 50 else None
            
            logger.warning(f"未找到文章内容: {article.url}")
            return None
                
        except Exception as e:
            logger.error(f"获取搜狐汽车文章详情失败 {article.url}: {e}")
            return None
