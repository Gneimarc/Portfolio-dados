"""Baixa os CSVs públicos da Olist de um espelho no Hugging Face.

Fonte original: Brazilian E-Commerce Public Dataset by Olist (Kaggle),
licença CC BY-NC-SA 4.0. Uso educacional/não comercial, com atribuição.
Se o download falhar, o projeto usa a base sintética de gerar_sintetico.py.
"""
import hashlib
import pathlib
import urllib.request

BASE_URL = "https://huggingface.co/datasets/aviahYadler/Olist_Ecommerce_Dataset/resolve/main"
ARQUIVOS = [
    "olist_customers_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]
DESTINO = pathlib.Path(__file__).parent / "brutos"

def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nome in ARQUIVOS:
        alvo = DESTINO / nome
        if alvo.exists() and alvo.stat().st_size > 0:
            print(f"ja existe: {nome} ({alvo.stat().st_size} bytes)")
            continue
        url = f"{BASE_URL}/{nome}"
        print(f"baixando {url}")
        urllib.request.urlretrieve(url, alvo)
        sha = hashlib.sha256(alvo.read_bytes()).hexdigest()
        print(f"ok: {nome} ({alvo.stat().st_size} bytes) sha256={sha}")

if __name__ == "__main__":
    main()
