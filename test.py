import requests

link = "https://google.com"

url = requests.get(link)

print(url.status_code)
