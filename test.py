import requests
from ddgs import DDGS

while True:
    try:
        url = requests.get("https://google.com", timeout=5)
        if url.status_code == 200:
            break
        else:
            input("Something went wrong, press Enter to try again")              
    except requests.exceptions.ConnectionError:
        input("Please Check your internet connection, press Enter to try again")
    except requests.exceptions.Timeout:
        input("connection timed out, press Enter try again")
    except Exception as e:
        input(f"something went wrong {e}, press Enter to try again")


def search_with_text(topic, count):
    with DDGS() as ddgs:
        results = list(ddgs.text(topic, max_results = count))

        for i, item in enumerate(results, start = 1):
            print(item.get('title'))
            print(item.get('href') or item.get('url'))

def search_with_news(topic, count):
    with DDGS() as ddgs:
        results = list(ddgs.news(topic, max_results = count))
        for i, item in enumerate(results, start = 1):
            print(item.get('title'))
            print(item.get('url') or item.get('href'))

method1 = input("Please enter your topic: ")

while True:
    method2 = input("Choose what kind of method P.S news, text, both: ").lower().strip()

    if method2 in ["news", "text", "both"]:
        break
    else:
        print("Please enter the  method") 
        
while True:
    try:
        method3 = int(input("How many resources should i check? (more = slower) "))
        if 1 <= method3 <= 30:
            break                   
        else:
            int(input("Please write number that less than 30 "))
    except ValueError:
        int(input("Please write the number "))        




if method2 == "news":
    print(f"Searching news for {method1}")
    search_with_news(method1, method3)
elif method2 == "text":
    print(f"Searching for {method1} keywords")
    search_with_text(method1, method3)
elif method2 == "both":
    print(f"Searching for both {method1}")
    print("\n---News---")
    search_with_news(method1, method3)
    print("\n---Text---")
    search_with_text(method1, method3)
