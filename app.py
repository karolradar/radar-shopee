
import time
import json
import hashlib
import requests
import pandas as pd
import streamlit as st
from io import BytesIO

URL = "https://open-api.affiliate.shopee.com.br/graphql"

st.set_page_config(
    page_title="Radar Shopee",
    page_icon="🛍️",
    layout="wide"
)

st.title("🛍️ RADAR SHOPEE")
st.write("Encontre produtos com boas oportunidades de comissão.")

def consultar_shopee(query, app_id, secret):
    timestamp = str(int(time.time()))

    payload = json.dumps(
        {"query": query},
        separators=(",", ":"),
        ensure_ascii=False
    )

    assinatura = hashlib.sha256(
        (app_id + timestamp + payload + secret).encode("utf-8")
    ).hexdigest()

    headers = {
        "Content-Type": "application/json",
        "Authorization": (
            f"SHA256 Credential={app_id}, "
            f"Timestamp={timestamp}, "
            f"Signature={assinatura}"
        )
    }

    resposta = requests.post(
        URL,
        data=payload.encode("utf-8"),
        headers=headers,
        timeout=60
    )
    resposta.raise_for_status()
    return resposta.json()


def buscar_produtos(app_id, secret):
    produtos = []
    pagina = 1

    while pagina <= 50:
        consulta = f"""
        query {{
          productOfferV2(
            keyword: "",
            listType: 0,
            sortType: 5,
            page: {pagina},
            limit: 50
          ) {{
            nodes {{
              itemId
              productName
              commissionRate
              sellerCommissionRate
              shopeeCommissionRate
              commission
              sales
              priceMin
              priceMax
              ratingStar
              productLink
              offerLink
              imageUrl
              shopName
            }}
            pageInfo {{
              page
              limit
              hasNextPage
            }}
          }}
        }}
        """

        resultado = consultar_shopee(
            consulta, app_id, secret
        )

        if resultado.get("errors"):
            raise Exception(str(resultado["errors"]))

        dados = resultado.get(
            "data", {}
        ).get("productOfferV2", {})

        produtos.extend(dados.get("nodes", []))

        if not dados.get("pageInfo", {}).get("hasNextPage"):
            break

        pagina += 1
        time.sleep(0.3)

    return produtos


with st.sidebar:
    st.header("Configuração")
    app_id = st.text_input("APP ID", type="password")
    secret = st.text_input("SECRET", type="password")

    buscar = st.button(
        "🔎 Buscar oportunidades",
        use_container_width=True
    )

if buscar:
    if not app_id or not secret:
        st.error("Informe seu APP ID e SECRET.")
    else:
        try:
            with st.spinner("Buscando produtos na Shopee..."):
                ofertas = buscar_produtos(app_id, secret)

            if not ofertas:
                st.warning("Nenhum produto encontrado.")
            else:
                df = pd.DataFrame(ofertas)

                df["comissao_percentual"] = (
                    pd.to_numeric(
                        df["commissionRate"],
                        errors="coerce"
                    ) * 100
                )

                vendas = pd.to_numeric(
                    df["sales"], errors="coerce"
                ).fillna(0)

                comissao = df["comissao_percentual"]

                df["OPORTUNIDADE"] = "BAIXA"

                df.loc[
                    (comissao >= 15) & (vendas >= 100),
                    "OPORTUNIDADE"
                ] = "ALTA"

                df.loc[
                    (comissao >= 10) & (vendas >= 30) &
                    (df["OPORTUNIDADE"] != "ALTA"),
                    "OPORTUNIDADE"
                ] = "MÉDIA"

                df = df.sort_values(
                    "comissao_percentual",
                    ascending=False
                )
                st.session_state["produtos_radar"] = df.copy()

                st.success(
                    f"{len(df)} produtos encontrados!"
                )

                c1, c2, c3 = st.columns(3)
                c1.metric("Produtos", len(df))
                c2.metric(
                    "Comissão máxima",
                    f"{df['comissao_percentual'].max():.1f}%"
                )
                c3.metric(
                    "Oportunidades altas",
                    int((df["OPORTUNIDADE"] == "ALTA").sum())
                )

                filtro = st.selectbox(
                    "Filtrar oportunidades",
                    ["TODAS", "ALTA", "MÉDIA", "BAIXA"]
                )

                exibicao = df.copy()

                if filtro != "TODAS":
                    exibicao = exibicao[
                        exibicao["OPORTUNIDADE"] == filtro
                    ]

                colunas = [
                    "productName",
                    "shopName",
                    "priceMin",
                    "commissionRate",
                    "comissao_percentual",
                    "sales",
                    "ratingStar",
                    "OPORTUNIDADE",
                    "offerLink"
                ]

                colunas = [
                    c for c in colunas if c in exibicao.columns
                ]

                st.dataframe(
    exibicao[colunas],
    use_container_width=True,
    hide_index=True,
    column_config={
        "offerLink": st.column_config.LinkColumn(
            "Link do produto",
            display_text="Abrir na Shopee"
        )
    }
)
                    
                    
    
            

                arquivo = BytesIO()
                with pd.ExcelWriter(
                    arquivo, engine="openpyxl"
                ) as writer:
                    df.to_excel(
                        writer,
                        index=False,
                        sheet_name="Radar Shopee"
                    )

                st.download_button(
                    "📥 Baixar planilha Excel",
                    data=arquivo.getvalue(),
                    file_name="radar_shopee.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

                st.caption(
                    "A classificação considera comissão e vendas. "
                    "Não representa a quantidade de afiliados concorrentes."
                )

        except Exception as erro:
            st.error(f"Não foi possível consultar a Shopee: {erro}")
