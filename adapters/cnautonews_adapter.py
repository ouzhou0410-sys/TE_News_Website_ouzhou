"""
中国汽车报适配器
支持点击"查看更多资讯"按钮加载更多文章
"""
import requests
import logging
from typing import List, Optional
import time
import random

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS
from html_parser import NewsParser

logger = logging.getLogger(__name__)

# 尝试导入 Selenium
try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from webdriver_manager.chrome import ChromeDriverManager
    from selenium.webdriver.chrome.service import Service
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    logger.warning("Selenium 未安装，将使用普通请求模式（不支持点击加载更多）")

from utils import create_chrome_driver


class CnAutoNewsAdapter(BaseSiteAdapter):
    """中国汽车网站点适配器"""

    @property
    def site_name(self) -> str:
        return "cnautonews"

    def __init__(self, keywords: List[str], max_articles: int = 200, min_date: str = "2026-05-27", use_selenium: bool = False, max_pages: int = 50):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "http://www.cnautonews.com"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        self.parser = NewsParser(self.base_url)
        # 栏目配置 - 只抓取要闻栏目
        self.category_ids = [
            ('160', '要闻'),
        ]
        # 分页配置
        self.use_selenium = use_selenium and SELENIUM_AVAILABLE
        self.max_pages = max_pages  # 最大爬取页数（默认10页）
        self.driver = None

    def fetch_article_list(self) -> List[Article]:
        articles = []
        logger.info(f"开始从 {len(self.category_ids)} 个栏目抓取文章列表")
    
        for cat_id, cat_name in self.category_ids:
            logger.info(f"正在处理栏目: {cat_name} (ID: {cat_id})")
            
            # 使用直接构造分页URL的方式
            category_articles = self._fetch_with_pagination(cat_id, cat_name)
                
            articles.extend(category_articles)
            logger.info(f"栏目 {cat_name} 抓取了 {len(category_articles)} 篇文章")
            time.sleep(random.uniform(1.0, 2.0))
    
        return articles[:self.max_articles * 2]
        
    def _fetch_with_pagination(self, cat_id: str, cat_name: str) -> List[Article]:
        """使用直接构造分页URL的方式爬取文章"""
        articles = []
        seen_urls = set()  # 用于去重
        
        logger.info(f"开始分页爬取栏目: {cat_name} (ID: {cat_id}), 最大页数: {self.max_pages}")
        
        for page_num in range(1, self.max_pages + 1):
            # 检查是否已达到最大文章数
            if len(articles) >= self.max_articles * 2:
                logger.info(f"已达到最大文章数限制 ({self.max_articles * 2})，停止爬取")
                break
            
            # 构造分页URL
            url = f"{self.base_url}/yaowen/list_{cat_id}_{page_num}.html"
            logger.info(f"正在爬取第 {page_num}/{self.max_pages} 页: {url}")
            
            try:
                # 使用重试机制（海外服务器访问国内站点可能超时）
                resp = None
                for retry in range(3):
                    try:
                        resp = self.session.get(url, timeout=30)
                        break
                    except Exception as req_err:
                        if retry < 2:
                            wait = (retry + 1) * 3
                            logger.warning(f"第 {page_num} 页请求失败 (尝试{retry+1}/3): {req_err}，{wait}秒后重试...")
                            time.sleep(wait)
                        else:
                            raise
                
                # 检查404或请求失败
                if resp.status_code == 404:
                    logger.warning(f"第 {page_num} 页返回404，停止爬取")
                    break
                
                if resp.status_code != 200:
                    logger.warning(f"第 {page_num} 页请求失败 (HTTP {resp.status_code})，继续下一页")
                    continue
                
                resp.encoding = 'utf-8'
                
                # 由于页面是通过JS动态加载的，我们需要从JS文件中获取数据
                # 尝试获取该页对应的JS数据文件
                js_index_url = f"{self.base_url}/js/{cat_id}/mi4_page_articles_guide.js"
                logger.info(f"正在获取JS索引文件: {js_index_url}")
                js_resp = None
                for retry in range(3):
                    try:
                        js_resp = self.session.get(js_index_url, timeout=30)
                        break
                    except Exception as req_err:
                        if retry < 2:
                            wait = (retry + 1) * 3
                            logger.warning(f"JS索引请求失败 (尝试{retry+1}/3): {req_err}，{wait}秒后重试...")
                            time.sleep(wait)
                        else:
                            raise
                
                if js_resp.status_code != 200:
                    logger.warning(f"无法获取JS索引文件 (HTTP {js_resp.status_code})")
                    break
                
                js_resp.encoding = 'utf-8'
                logger.info(f"JS索引文件获取成功，长度: {len(js_resp.text)}")
                
                # 解析JS索引文件，找到对应页码的数据文件
                import re
                page_pattern = rf'"{page_num}":\s*"([^"]+)"'
                match = re.search(page_pattern, js_resp.text)
                
                if not match:
                    logger.info(f"第 {page_num} 页没有对应的数据文件，停止爬取")
                    break
                
                data_filename = match.group(1)
                data_js_url = f"{self.base_url}/js/{cat_id}/{data_filename}"
                logger.info(f"获取数据文件: {data_js_url}")
                
                # 获取数据文件（带重试）
                data_resp = None
                for retry in range(3):
                    try:
                        data_resp = self.session.get(data_js_url, timeout=30)
                        break
                    except Exception as req_err:
                        if retry < 2:
                            wait = (retry + 1) * 3
                            logger.warning(f"数据文件请求失败 (尝试{retry+1}/3): {req_err}，{wait}秒后重试...")
                            time.sleep(wait)
                        else:
                            raise
                if data_resp.status_code != 200:
                    logger.warning(f"第 {page_num} 页数据文件请求失败 (HTTP {data_resp.status_code})")
                    break
                
                data_resp.encoding = 'utf-8'
                logger.info(f"数据文件获取成功，长度: {len(data_resp.text)}")
                
                # 解析JSON数组
                json_match = re.search(r'\[([^\]]+)\]', data_resp.text)
                if not json_match:
                    logger.warning(f"第 {page_num} 页数据文件格式错误")
                    break
                
                import json
                try:
                    articles_data = json.loads(f'[{json_match.group(1)}]')
                except Exception as e:
                    logger.error(f"第 {page_num} 页JSON解析失败: {e}")
                    break
                
                # 转换为Article对象
                page_articles = []
                for item in articles_data:
                    title = item.get('title', '')
                    url = item.get('url', '')
                    pub_date = item.get('pub_date', '')
                    
                    if not title or not url:
                        continue
                    
                    # 去重检查
                    if url not in seen_urls:
                        seen_urls.add(url)
                        article = Article(
                            title=title[:200],
                            publish_time=pub_date,
                            url=url,
                            category=cat_name,
                            source="中国汽车报"
                        )
                        page_articles.append(article)
                
                # 检查是否返回空文章列表
                if not page_articles:
                    logger.info(f"第 {page_num} 页没有文章，停止爬取")
                    break
                
                # 添加新文章到总列表
                new_count = len(page_articles)
                articles.extend(page_articles)
                logger.info(f"第 {page_num} 页获取 {new_count} 篇文章，总计 {len(articles)} 篇")
                
                # 随机延迟
                time.sleep(random.uniform(1.0, 2.0))
                
            except Exception as e:
                logger.error(f"爬取第 {page_num} 页失败: {e}")
                break
        
        logger.info(f"分页爬取完成，共获取 {len(articles)} 篇文章")
        return articles
    
    def _fetch_with_selenium(self, cat_id: str, cat_name: str) -> List[Article]:
        """使用 Selenium 遍历分页（保留备用）"""
        articles = []
        logger.info(f"启动浏览器访问栏目: {cat_name} (ID: {cat_id})")
            
        try:
            self.driver = create_chrome_driver(headless=True)
            if not self.driver:
                raise RuntimeError("无法创建 Chrome WebDriver")
                
            # 遍历多个分页
            for page_num in range(1, self.max_pages + 1):
                if len(articles) >= self.max_articles * 2:
                    break
                        
                url = f"{self.base_url}/yaowen/list_{cat_id}_{page_num}.html"
                logger.info(f"正在爬取第 {page_num}/{self.max_pages} 页: {url}")
                    
                try:
                    self.driver.get(url)
                    time.sleep(2)  # 等待页面加载
                        
                    # 解析当前页文章
                    page_articles = self._parse_articles_from_driver(cat_id, cat_name)
                    new_count = len([a for a in page_articles if a.url not in [existing.url for existing in articles]])
                    articles.extend(page_articles[len(articles):])
                        
                    if new_count > 0:
                        logger.info(f"第 {page_num} 页新增 {new_count} 篇文章，总计 {len(articles)} 篇")
                    else:
                        logger.info(f"第 {page_num} 页没有新文章，停止爬取")
                        break
                        
                except Exception as e:
                    logger.error(f"爬取第 {page_num} 页失败: {e}")
                    break
                
            logger.info(f"Selenium 模式共获取 {len(articles)} 篇文章")
                
        except Exception as e:
            logger.error(f"Selenium 抓取失败: {e}，回退到分页URL模式")
            articles = self._fetch_with_pagination(cat_id, cat_name)
        finally:
            if self.driver:
                try:
                    self.driver.quit()
                except:
                    pass
            
        return articles
        
    def _parse_articles_from_driver(self, cat_id: str, cat_name: str) -> List[Article]:
        """从 Selenium driver 中解析文章"""
        articles = []
        try:
            from bs4 import BeautifulSoup
            html = self.driver.page_source
            soup = BeautifulSoup(html, 'html.parser')
                
            # 查找所有文章链接
            all_links = soup.find_all('a', href=True)
            seen_urls = set()
                
            for link in all_links:
                href = link.get('href', '')
                # 匹配文章链接格式
                if f'/yaowen/' in href and 'detail_' in href:
                    if href in seen_urls:
                        continue
                    seen_urls.add(href)
                        
                    title = link.get_text(strip=True)
                    if title and len(title) > 5:
                        full_url = href if href.startswith('http') else f"{self.base_url}{href}"
                        article = Article(
                            title=title[:200],
                            publish_time=None,  # 后续从详情页获取
                            url=full_url,
                            category=cat_name,
                            source="中国汽车报"
                        )
                        articles.append(article)
        except Exception as e:
            logger.error(f"解析文章失败: {e}")
            
        return articles
        
    def _fetch_with_js(self, cat_id: str, cat_name: str) -> List[Article]:
        """使用 JS 索引文件方式（原有逻辑）"""
        articles = []
        min_per_category = max(5, self.max_articles // len(self.category_ids))
            
        try:
            # 获取索引 JS 文件
            index_js_url = f"{self.base_url}/js/{cat_id}/mi4_page_articles_guide.js"
            resp = self.session.get(index_js_url, timeout=10)
            if resp.status_code != 200:
                return articles
                
            # 解析日期映射
            date_mapping = self.parser.parse_js_index_map(resp.text)
            if not date_mapping:
                return articles
                
            # 按日期从新到旧获取数据
            sorted_dates = sorted(date_mapping.keys(), reverse=True)
                
            for date_str in sorted_dates:
                if len(articles) >= min_per_category:
                    break
                    
                filename = date_mapping[date_str]
                data_js_url = f"{self.base_url}/js/{cat_id}/{filename}"
                    
                resp = self.session.get(data_js_url, timeout=10)
                if resp.status_code != 200:
                    continue
                    
                # 解析文章列表
                article_list = self.parser.parse_js_article_list(resp.text)
                    
                for item in article_list:
                    if len(articles) >= min_per_category:
                        break
                        
                    url = item['url']
                    if any(a.url == url for a in articles):
                        continue
                        
                    article = Article(
                        title=item['title'],
                        publish_time=item.get('publish_time'),
                        url=url,
                        category=cat_name,
                        source="中国汽车报"
                    )
                    articles.append(article)
                    
                time.sleep(random.uniform(0.5, 1.5))
                    
        except Exception as e:
            logger.error(f"抓取栏目 {cat_name} 失败: {e}")
            
        return articles

    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            
            parsed_article = self.parser.parse_article_detail(resp.text, article.url)
            if parsed_article:
                article.content = parsed_article.content
                if not article.author:
                    article.author = parsed_article.author
                # 从详情页重新提取发布日期，确保准确性
                if parsed_article.publish_time:
                    article.publish_time = parsed_article.publish_time
                return article
            return None
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
