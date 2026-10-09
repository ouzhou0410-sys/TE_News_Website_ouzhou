"""
中国汽车工业协会 (CAAM) 适配器
针对 http://www.caam.org.cn/ 的传统 CMS HTML 解析
严格按照 div.box-b > ul > li > a 结构解析
"""
import requests
import logging
from typing import List, Optional
from datetime import datetime
import time
import random
from bs4 import BeautifulSoup

from adapters.base_adapter import BaseSiteAdapter
from models.article import Article
from utils import DEFAULT_HEADERS

logger = logging.getLogger(__name__)


class CaamAdapter(BaseSiteAdapter):
    """中国汽车工业协会站点适配器"""

    @property
    def site_name(self) -> str:
        return "caam"

    def __init__(self, keywords: List[str], max_articles: int = 100, min_date: str = "2026-05-27"):
        super().__init__(keywords, max_articles, min_date)
        self.base_url = "http://www.caam.org.cn"
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        # 新闻栏目路径 - 所有主要栏目(20个)，使用完整列表页URL格式
        self.categories = [
            # 行业政策
            "/chn/9/cate_95/list_1.html",
            "/chn/9/cate_96/list_1.html",
            "/chn/9/cate_97/list_1.html",
            "/chn/9/cate_98/list_1.html",
            "/chn/9/cate_99/list_1.html",
            "/chn/9/cate_100/list_1.html",
            "/chn/9/cate_101/list_1.html",
            "/chn/9/cate_102/list_1.html",
            "/chn/9/cate_103/list_1.html",
            "/chn/9/cate_104/list_1.html",
            "/chn/9/cate_105/list_1.html",
            "/chn/9/cate_106/list_1.html",
            "/chn/9/cate_107/list_1.html",
            # 标准法规
            "/chn/10/cate_109/list_1.html",
            "/chn/10/cate_110/list_1.html",
            "/chn/10/cate_111/list_1.html",
            "/chn/10/cate_112/list_1.html",
            "/chn/10/cate_113/list_1.html",
            "/chn/10/cate_412/list_1.html",
            "/chn/10/cate_114/list_1.html",
        ]
        self.max_pages_per_category = 1  # 每个栏目只抓取第1页

    def fetch_article_list(self) -> List[Article]:
        """从列表页 HTML 解析文章，严格按照 div.box-b > ul > li > a 结构"""
        articles = []
        logger.info(f"开始从 {len(self.categories)} 个栏目抓取文章列表")
        
        # 计算每个栏目至少抓取的数量，确保均衡
        min_per_category = max(5, self.max_articles // len(self.categories))
        
        for cat_path in self.categories:
            category_articles = []
            
            # 分页爬取
            for page in range(1, self.max_pages_per_category + 1):
                # 构造分页URL
                if page == 1:
                    url = f"{self.base_url}{cat_path}"
                else:
                    # 替换 list_1.html 为 list_{page}.html
                    url = f"{self.base_url}{cat_path.replace('list_1.html', f'list_{page}.html')}"
                
                logger.info(f"正在处理栏目: {url} (第{page}页)")
                
                try:
                    resp = self.session.get(url, timeout=10)
                    
                    # 检查是否是404页面或空页面
                    if resp.status_code == 404:
                        logger.info(f"栏目 {url} 返回404，停止该栏目爬取")
                        break
                    
                    resp.encoding = 'utf-8'
                    soup = BeautifulSoup(resp.text, 'html.parser')
                    
                    # 查找文章列表 - 支持两种结构
                    all_lis = []
                    
                    # 结构1: div.box-b > ul > li (标准法规栏目)
                    all_box_b = soup.find_all('div', class_='box-b')
                    for box_b in all_box_b:
                        ul_tag = box_b.find('ul')
                        if ul_tag:
                            lis = ul_tag.find_all('li')
                            all_lis.extend(lis)
                    
                    # 结构2: div.newsDiv > ul > li (行业政策栏目)
                    news_div = soup.find('div', class_='newsDiv')
                    if news_div:
                        ul_tag = news_div.find('ul')
                        if ul_tag:
                            lis = ul_tag.find_all('li')
                            all_lis.extend(lis)
                    
                    if len(all_lis) == 0:
                        logger.info(f"栏目 {url} 未找到文章列表，停止该栏目爬取")
                        break
                    
                    logger.info(f"找到 {len(all_lis)} 个 li 元素")
                    
                    # 如果本页没有文章，停止爬取该栏目
                    if len(all_lis) == 0:
                        logger.info(f"栏目 {url} 本页无文章，停止该栏目爬取")
                        break
                    
                    page_articles = 0
                    for li in all_lis:
                        if len(category_articles) >= min_per_category:
                            break
                        
                        # 每个 li 中查找 a 标签
                        a_tag = li.find('a')
                        if not a_tag:
                            continue
                        
                        # 标题文本：尝试多种结构
                        title = None
                        title_span = a_tag.find('span', class_='cont')
                        if title_span:
                            title = title_span.get_text(strip=True)
                        else:
                            # 尝试 newsDiv 结构
                            title_span = a_tag.find('span', class_='content')
                            if title_span:
                                title = title_span.get_text(strip=True)
                        
                        if not title:
                            continue
                        
                        # 发布时间：尝试多种结构
                        time_span = a_tag.find('span', class_='time')
                        if not time_span:
                            # 尝试 newsDiv 结构
                            time_span = a_tag.find('span', class_='year')
                        
                        publish_time = None
                        if time_span:
                            publish_time = time_span.get_text(strip=True)
                            # 清理日期格式，如 [2026. 04. 28] -> 2026-04-28 或 2026.04.28 -> 2026-04-28
                            import re
                            publish_time = re.sub(r'[\[\]]', '', publish_time)
                            publish_time = re.sub(r'\s+', '', publish_time)
                            publish_time = publish_time.replace('.', '-')
                        
                        href = a_tag.get('href')
                        if not href:
                            continue
                        
                        # 处理相对链接
                        if href.startswith('/'):
                            full_url = self.base_url + href
                        elif href.startswith('http'):
                            full_url = href
                        else:
                            # 相对于当前目录
                            current_dir = url.rsplit('/', 1)[0]
                            full_url = f"{current_dir}/{href}"
                        
                        # 简单去重
                        if any(a.url == full_url for a in articles):
                            continue
                        
                        # 日期过滤：检查文章日期是否 >= min_date
                        if publish_time:
                            try:
                                article_date = datetime.strptime(publish_time, "%Y-%m-%d")
                                min_date_obj = datetime.strptime(self.min_date, "%Y-%m-%d")
                                if article_date < min_date_obj:
                                    logger.debug(f"跳过文章（日期早于{self.min_date}）: {title} ({publish_time})")
                                    continue
                            except ValueError:
                                logger.warning(f"日期格式错误: {publish_time}")
                        
                        article = Article(
                            title=title,
                            publish_time=publish_time or datetime.now().strftime("%Y-%m-%d"),
                            url=full_url,
                            category="协会动态",
                            source="中国汽车工业协会"
                        )
                        category_articles.append(article)
                        articles.append(article)
                        page_articles += 1
                    
                    logger.info(f"栏目 {url} 第{page}页抓取了 {page_articles} 篇文章")
                    
                    # 如果已达到该栏目标标数量，停止
                    if len(category_articles) >= min_per_category:
                        break
                    
                    time.sleep(random.uniform(1.0, 2.0))
                    
                except Exception as e:
                    logger.error(f"抓取栏目 {url} 失败: {e}")
                    break
            
            logger.info(f"栏目 {cat_path} 共抓取了 {len(category_articles)} 篇文章")
            time.sleep(random.uniform(1.0, 2.0))

        return articles[:self.max_articles * 2]



    def fetch_article_detail(self, article: Article) -> Optional[Article]:
        try:
            resp = self.session.get(article.url, timeout=10)
            resp.encoding = 'utf-8'
            soup = BeautifulSoup(resp.text, 'html.parser')
            
            # 移除脚本和样式
            for script in soup(["script", "style"]):
                script.decompose()
            
            # 从详情页HTML中提取真实日期
            import re
            html_text = resp.text
            date_match = re.search(r'(\d{4}-\d{2}-\d{2})', html_text)
            if date_match:
                article.publish_time = date_match.group(1)
            
            # 查找正文容器（根据实际网站结构调整）
            content_div = soup.find('div', class_='content') or \
                          soup.find('div', id='content') or \
                          soup.find('div', class_='article-content')
            
            if content_div:
                article.content = content_div.get_text(separator='\n', strip=True)
                return article
            else:
                # 如果找不到特定容器，尝试获取 body 文本
                article.content = soup.body.get_text(separator='\n', strip=True) if soup.body else ""
                return article
                
        except Exception as e:
            logger.error(f"获取详情失败 {article.url}: {e}")
            return None
