import requests

url = requests.get("https://google.com")

print(url.status_code)
