"""Baixa os CSVs públicos da Olist de um espelho no Hugging Face.

Objetivo:
    Obter a base bruta, sem autenticação, para alimentar a construção do
    modelo estrela executada por 'construir_modelo.py'.

Entradas:
    Os 8 arquivos CSV listados em ARQUIVOS, servidos pelo espelho público
    definido em BASE_URL. Nenhum parâmetro de linha de comando.

Saídas:
    Os mesmos 8 arquivos gravados em 'dados/brutos/', um por tabela da
    fonte (pedidos, itens, clientes, produtos, vendedores, pagamentos,
    avaliações e tradução de categorias), mais o registro em tela do
    tamanho e do SHA-256 de cada arquivo baixado.

Fonte original: Brazilian E-Commerce Public Dataset by Olist (Kaggle),
licença CC BY-NC-SA 4.0, uso não comercial com atribuição.
Se o download falhar, o pipeline pode ser exercitado com a base sintética
gerada por 'gerar_sintetico.py', que reproduz o mesmo esquema.
"""
import hashlib
import pathlib
import urllib.request

# Espelho público da base: dispensa credencial do Kaggle e torna a
# obtenção reproduzível por qualquer pessoa que clone o repositório.
BASE_URL = "https://huggingface.co/datasets/aviahYadler/Olist_Ecommerce_Dataset/resolve/main"
# Conjunto mínimo consumido pelo modelo: cada arquivo corresponde a uma
# tabela da fonte e é lido pelo nome exato em 'construir_modelo.py'.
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
# Destino ancorado na pasta deste arquivo, e não na pasta de trabalho:
# o comando 'python3 dados/baixar_olist.py' funciona de qualquer diretório.
DESTINO = pathlib.Path(__file__).parent / "brutos"

def main() -> None:
    """Baixa os arquivos ausentes e registra tamanho e SHA-256 de cada um.

    Arquivo já presente e não vazio é mantido, o que torna a execução
    retomável após uma interrupção sem repetir downloads concluídos.
    """
    # parents=True cria 'dados/brutos/' se preciso; exist_ok=True mantém
    # a execução idempotente quando a pasta já existe.
    DESTINO.mkdir(parents=True, exist_ok=True)
    for nome in ARQUIVOS:
        alvo = DESTINO / nome
        # Tamanho maior que zero descarta resíduo de download interrompido
        # antes da escrita; arquivo vazio é baixado novamente.
        if alvo.exists() and alvo.stat().st_size > 0:
            print(f"ja existe: {nome} ({alvo.stat().st_size} bytes)")
            continue
        url = f"{BASE_URL}/{nome}"
        print(f"baixando {url}")
        # Biblioteca padrão apenas: a etapa de obtenção não exige
        # dependência externa nem credencial.
        urllib.request.urlretrieve(url, alvo)
        # O hash é impresso para conferência e auditoria da cópia local;
        # ele não é comparado a um valor esperado nesta etapa.
        sha = hashlib.sha256(alvo.read_bytes()).hexdigest()
        print(f"ok: {nome} ({alvo.stat().st_size} bytes) sha256={sha}")

# Execução direta pelo comando 'python3 dados/baixar_olist.py'; importar
# o módulo não dispara download.
if __name__ == "__main__":
    main()
