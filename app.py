from flask import Flask, request, jsonify, render_template
from linkedin_scraper import Company, actions
from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import mysql.connector
from dotenv import load_dotenv
import os
import time

load_dotenv()
app = Flask(__name__)

def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "jain@2022"),
        database=os.getenv("DB_NAME", "linkedin_scraper"),
        port=int(os.getenv("DB_PORT", 3307))
    )

def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS pages (
        id INT AUTO_INCREMENT PRIMARY KEY,
        linkedin_id VARCHAR(100) UNIQUE,
        name VARCHAR(255),
        url VARCHAR(500),
        description TEXT,
        website VARCHAR(255),
        industry VARCHAR(255),
        followers INT,
        headcount INT,
        profile_pic VARCHAR(500),
        specialities TEXT
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS posts (
        id INT AUTO_INCREMENT PRIMARY KEY,
        post_id VARCHAR(100),
        content TEXT,
        likes INT,
        page_id INT,
        FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS employees (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(255),
        title VARCHAR(255),
        page_id INT,
        FOREIGN KEY (page_id) REFERENCES pages(id) ON DELETE CASCADE
    )
    """)
    conn.commit()
    cursor.close()
    conn.close()

create_tables()

def scrape_page(page_url):
    driver = webdriver.Chrome()
    try:
        try:
            actions.login(driver, os.getenv("LINKEDIN_EMAIL"), os.getenv("LINKEDIN_PASSWORD"))
            print("Logged in successfully")
        except NoSuchElementException:
            print("Login elements not found. Continuing without login...")

        company = Company(page_url, driver=driver, scrape=True)
        time.sleep(2)

        last_height = driver.execute_script("return document.body.scrollHeight")
        for _ in range(10):  
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
            new_height = driver.execute_script("return document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height

        conn = get_db_connection()
        cursor = conn.cursor()

        specialities = getattr(company, "specialities", [])
        specialities_str = ",".join([str(s) for s in specialities])

        linkedin_id = getattr(company, "linkedin_id", "")
        cursor.execute("""
            INSERT IGNORE INTO pages
            (linkedin_id, name, url, description, website, industry, followers, headcount, profile_pic, specialities)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            linkedin_id,
            getattr(company, "name", ""),
            page_url,
            getattr(company, "about_us", ""),
            getattr(company, "website", ""),
            getattr(company, "industry", ""),
            getattr(company, "followers", 0),
            getattr(company, "employees", 0),
            getattr(company, "logo", ""),
            specialities_str
        ))
        conn.commit()

        cursor.execute("SELECT id FROM pages WHERE linkedin_id=%s", (linkedin_id,))
        page_id = cursor.fetchone()[0]

        posts_fetched = getattr(company, "posts", [])
        print(f"Posts fetched: {len(posts_fetched)}")
        for p in posts_fetched[:25]:
            try:
                content = getattr(p, "text", "")
                if not isinstance(content, str):
                    content = str(content)
                cursor.execute("""
                    INSERT INTO posts (post_id, content, likes, page_id)
                    VALUES (%s,%s,%s,%s)
                """, (getattr(p, "post_id", ""), content, getattr(p, "likes", 0), page_id))
            except Exception as e:
                print("Skipping post due to error:", e)

        employees_fetched = getattr(company, "employees_data", [])
        print(f"Employees fetched: {len(employees_fetched)}")
        for e in employees_fetched[:50]:
            try:
                name = str(e.get("name", "")) if isinstance(e, dict) else str(e)
                title = str(e.get("title", "")) if isinstance(e, dict) else ""
                cursor.execute("""
                    INSERT INTO employees (name, title, page_id)
                    VALUES (%s,%s,%s)
                """, (name, title, page_id))
            except Exception as e:
                print("Skipping employee due to error:", e)

        conn.commit()
        cursor.close()
        conn.close()

    except TimeoutException:
        print("Timed out while fetching employees or posts. Skipping...")
    finally:
        driver.quit()

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/page/temp')
def fetch_page():
    url = request.args.get("url")
    if not url:
        return jsonify({"error": "URL parameter is required"}), 400
    scrape_page(url)
    return jsonify({"message": "Page scraped successfully"})

@app.route('/pages')
def search_pages():
    name = request.args.get("name", "")
    industry = request.args.get("industry", "")
    min_followers = request.args.get("min_followers", 0, type=int)
    max_followers = request.args.get("max_followers", 1000000000, type=int)
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 10, type=int)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("""
        SELECT * FROM pages
        WHERE name LIKE %s AND industry LIKE %s AND followers BETWEEN %s AND %s
        LIMIT %s OFFSET %s
    """, (f"%{name}%", f"%{industry}%", min_followers, max_followers, per_page, (page-1)*per_page))
    data = cursor.fetchall()
    cursor.close()
    conn.close()
    return jsonify(data)

@app.route('/page/<linkedin_id>')
def page_details(linkedin_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM pages WHERE linkedin_id=%s", (linkedin_id,))
    page = cursor.fetchone()
    if not page:
        return jsonify({"error": "Page not found"}), 404

    cursor.execute("SELECT content, likes FROM posts WHERE page_id=%s LIMIT 15", (page["id"],))
    posts = cursor.fetchall()

    cursor.execute("SELECT name, title FROM employees WHERE page_id=%s LIMIT 15", (page["id"],))
    employees = cursor.fetchall()

    cursor.close()
    conn.close()

    return jsonify({
        "page": page,
        "posts": posts,
        "employees": employees
    })

if __name__ == "__main__":
    app.run(debug=True)
