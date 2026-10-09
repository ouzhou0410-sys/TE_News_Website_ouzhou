"""
程序入口
配置并启动爬虫
"""
import json
import logging
import sys
from datetime import datetime
from crawler import CnAutoNewsCrawler


def setup_logging():
    """配置日志系统"""
    # 创建日志格式
    log_format = '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
    
    # 配置根日志器
    logging.basicConfig(
        level=logging.INFO,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout),  # 输出到控制台
            logging.FileHandler(
                f'crawler_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log',
                encoding='utf-8'
            )  # 输出到文件
        ]
    )
    
    # 降低requests库的日志级别
    logging.getLogger('requests').setLevel(logging.WARNING)
    logging.getLogger('urllib3').setLevel(logging.WARNING)


def save_results(results: list, keywords: list, filename: str = 'news_results.json'):
    """
    保存爬取结果到JSON文件
    
    Args:
        results: 结果列表
        keywords: 关键词列表
        filename: 输出文件名
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n✓ 结果已保存到: {filename}")
        print(f"✓ 共保存 {len(results)} 篇文章")
    except Exception as e:
        print(f"✗ 保存文件失败: {str(e)}")


def save_urls_to_txt(articles: list, keywords: list, output_dir: str = 'output'):
    """
    将爬取到的URL保存到以关键词命名的txt文件中
    
    Args:
        articles: 文章列表
        keywords: 关键词列表
        output_dir: 输出目录
    """
    import os
    from datetime import datetime
    
    # 创建output目录
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    # 生成文件名：使用关键词组合命名
    keywords_str = '_'.join(keywords)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    txt_filename = f"{keywords_str}_{timestamp}.txt"
    txt_filepath = os.path.join(output_dir, txt_filename)
    
    try:
        with open(txt_filepath, 'w', encoding='utf-8-sig') as f:
            for article in articles:
                url = article.get('url', '')
                title = article.get('title', '')
                publish_time = article.get('publish_time', '')
                content = article.get('content', '')
                
                # 写入URL和基本信息
                f.write(f"URL: {url}\n")
                f.write(f"标题: {title}\n")
                f.write(f"发布时间: {publish_time}\n")
                if content:
                    f.write(f"正文:\n{content}\n")
                f.write("-" * 80 + "\n")
        
        print(f"✓ URL已保存到: {txt_filepath}")
        print(f"✓ 共保存 {len(articles)} 个URL")
        
    except Exception as e:
        print(f"✗ 保存URL文件失败: {str(e)}")


def main():
    """主函数"""
    import sys
    
    # 配置日志
    setup_logging()
    
    logger = logging.getLogger(__name__)
    
    logger.info("=" * 60)
    logger.info("中国汽车网新闻爬虫启动")
    logger.info("=" * 60)
    
    # 从命令行参数获取关键词，如果没有则使用默认值
    if len(sys.argv) > 1:
        # 支持多个关键词，用逗号分隔
        keywords_str = sys.argv[1]
        keywords = [kw.strip() for kw in keywords_str.split(',') if kw.strip()]
    else:
        keywords = ["新兴行业", "低空经济", "机器人", "无人物流"]  # 默认关键词
    
    max_articles = 5  # 最大爬取数量
    min_date = "2026-05-27"  # 最小日期：只爬取此日期之后的内容
    
    logger.info(f"关键词: {keywords}")
    logger.info(f"目标数量: {max_articles} 篇")
    
    try:
        # 创建爬虫实例
        crawler = CnAutoNewsCrawler(
            keywords=keywords,
            max_articles=max_articles,
            min_date=min_date
        )
        
        # 执行爬取
        articles = crawler.crawl()
        
        # 获取结果
        results = crawler.get_results()
        
        if results:
            # 保存JSON结果
            save_results(results, keywords)
            
            # 保存URL到txt文件
            save_urls_to_txt(results, keywords)
            
            # 打印摘要
            print("\n" + "=" * 60)
            print("爬取结果摘要:")
            print("=" * 60)
            for i, article in enumerate(results, 1):
                print(f"\n[{i}] {article['title']}")
                print(f"    时间: {article.get('publish_time', 'N/A')}")
                print(f"    作者: {article.get('author', 'N/A')}")
                print(f"    URL: {article['url']}")
        else:
            logger.warning("未找到相关文章")
            print("\n未找到符合关键词的新闻文章")
    
    except KeyboardInterrupt:
        logger.info("用户中断爬取")
        print("\n\n爬取被用户中断")
    except Exception as e:
        logger.error(f"爬虫运行异常: {str(e)}", exc_info=True)
        print(f"\n✗ 爬虫运行出错: {str(e)}")
        return 1
    
    logger.info("程序退出")
    return 0


if __name__ == '__main__':
    exit(main())
