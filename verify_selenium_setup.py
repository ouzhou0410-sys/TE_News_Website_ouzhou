#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Selenium 环境测试脚本
用于验证 GitHub Actions 环境中的 Selenium 是否正常工作
"""
import sys
import os

def test_selenium_import():
    """测试 Selenium 导入"""
    print("=" * 60)
    print("测试 1: 检查 Selenium 导入")
    print("=" * 60)
    
    try:
        from selenium import webdriver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from webdriver_manager.chrome import ChromeDriverManager
        from selenium.webdriver.chrome.service import Service
        print("✓ Selenium 导入成功")
        print(f"✓ Selenium 版本: {webdriver.__version__ if hasattr(webdriver, '__version__') else '未知'}")
        return True
    except ImportError as e:
        print(f" Selenium 导入失败: {e}")
        return False

def test_chrome_installation():
    """测试 Chrome 安装"""
    print("\n" + "=" * 60)
    print("测试 2: 检查 Chrome 安装")
    print("=" * 60)
    
    try:
        import subprocess
        result = subprocess.run(['google-chrome', '--version'], 
                              capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"✓ Chrome 已安装: {result.stdout.strip()}")
            return True
        else:
            print(f"✗ Chrome 检查失败")
            return False
    except Exception as e:
        print(f"✗ Chrome 检查异常: {e}")
        return False

def test_chromedriver_installation():
    """测试 ChromeDriver 安装"""
    print("\n" + "=" * 60)
    print("测试 3: 检查 ChromeDriver 安装")
    print("=" * 60)
    
    try:
        import subprocess
        result = subprocess.run(['chromedriver', '--version'], 
                              capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            print(f"✓ ChromeDriver 已安装: {result.stdout.strip()}")
            return True
        else:
            print(f"✗ ChromeDriver 检查失败")
            return False
    except Exception as e:
        print(f"✗ ChromeDriver 检查异常: {e}")
        return False

def test_selenium_browser():
    """测试 Selenium 能否启动浏览器"""
    print("\n" + "=" * 60)
    print("测试 4: 测试 Selenium 启动浏览器（无头模式）")
    print("=" * 60)
    
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.chrome.options import Options
        
        chrome_options = Options()
        chrome_options.add_argument('--headless')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        
        # 尝试使用系统安装的 ChromeDriver
        service = Service('/usr/local/bin/chromedriver')
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        print(f"✓ 浏览器启动成功")
        
        # 测试访问一个简单的网页
        driver.get('https://www.baidu.com')
        print(f"✓ 页面加载成功，标题: {driver.title}")
        
        driver.quit()
        print(f"✓ 浏览器关闭成功")
        return True
        
    except Exception as e:
        print(f"✗ Selenium 浏览器测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """主测试流程"""
    print("\n" + "🚀" * 30)
    print("开始 Selenium 环境测试")
    print("🚀" * 30 + "\n")
    
    results = []
    
    # 测试1: 导入
    results.append(("Selenium 导入", test_selenium_import()))
    
    # 测试2: Chrome
    results.append(("Chrome 安装", test_chrome_installation()))
    
    # 测试3: ChromeDriver
    results.append(("ChromeDriver 安装", test_chromedriver_installation()))
    
    # 如果前面都通过了，测试浏览器
    if all(r[1] for r in results[:3]):
        results.append(("Selenium 浏览器", test_selenium_browser()))
    else:
        print("\n⚠️  前置测试失败，跳过浏览器测试")
        results.append(("Selenium 浏览器", False))
    
    # 总结
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)
    
    for test_name, passed in results:
        status = "✓ 通过" if passed else "✗ 失败"
        print(f"{test_name:20s} : {status}")
    
    all_passed = all(r[1] for r in results)
    print("=" * 60)
    
    if all_passed:
        print("\n🎉 所有测试通过！Selenium 环境配置正确！")
        return 0
    else:
        print("\n❌ 部分测试失败，请检查环境配置")
        return 1

if __name__ == "__main__":
    sys.exit(main())
