import streamlit as st
from streamlit_gsheets import GSheetsConnection
from streamlit_drawable_canvas import st_canvas
from fpdf import FPDF
from PIL import Image
import sqlite3
import json
import hashlib
import os
import io
import uuid
from datetime import datetime, timezone, timedelta
import pandas as pd

# ==========================================
# CONFIGURAÇÕES DA AGÊNCIA (EDITE AQUI)
# ==========================================
NOME_AGENCIA = "PARTIU DIVAS"
CNPJ_AGENCIA = "66.218.916/0001-20"
CADASTUR_AGENCIA = "Em regularização / Informar nº"
CIDADE_UF = "Sorocaba/SP"
SENHA_ADMIN = st.secrets.get("SENHA_ADMIN", "admin123")
URL_SITE = st.secrets.get("URL_SITE", "http://localhost:8501")


os.makedirs("contratos_pdf", exist_ok=True)
DB_PATH = "partiu_divas.db"

st.set_page_config(page_title=f"{NOME_AGENCIA} - Contratos", page_icon="🚌", layout="centered")
st.markdown("""
    <style>
    header[data-testid="stHeader"] {display: none;}
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS viagens (
            id TEXT PRIMARY KEY,
            destino TEXT,
            data_viagem TEXT,
            embarque TEXT,
            retorno TEXT,
            inclusos TEXT,
            nao_inclusos TEXT,
            valor TEXT,
            condicoes_pagamento TEXT,
            prazo_inadimplencia TEXT,
            quorum_minimo TEXT,
            criado_em TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS contratos (
            id TEXT PRIMARY KEY,
            viagem_id TEXT,
            nome TEXT,
            cpf TEXT,
            rg TEXT,
            nascimento TEXT,
            telefone TEXT,
            instagram TEXT,
            email TEXT,
            endereco TEXT,
            emergencia_nome TEXT,
            emergencia_tel TEXT,
            alergia TEXT,
            medicacao TEXT,
            restricao_alimentar TEXT,
            acompanhantes_json TEXT,
            uso_imagem TEXT,
            uso_imagem_menor TEXT,
            ip_cliente TEXT,
            data_assinatura TEXT,
            hash_sha256 TEXT,
            pdf_path TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

def get_client_ip():
    try:
        headers = st.context.headers
        if "X-Forwarded-For" in headers:
            return headers["X-Forwarded-For"].split(",")[0].strip()
        return headers.get("Host", "IP Local / Rede Privada")
    except Exception:
        return "Registrado pelo Servidor"

class ContratoPDF(FPDF):
    def __init__(self, hash_code=""):
        super().__init__()
        self.hash_code = hash_code

    def header(self):
        if os.path.exists("logo.png"):
            self.image("logo.png", x=85, w=40)
            self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 6, f"{NOME_AGENCIA} - CNPJ: {CNPJ_AGENCIA}", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 8)
        self.cell(0, 4, f"Cadastur: {CADASTUR_AGENCIA} | {CIDADE_UF}", align="C", new_x="LMARGIN", new_y="NEXT")
        self.ln(4)

    def footer(self):
        self.set_y(-18)
        self.set_font("Helvetica", "I", 7)
        self.cell(0, 4, f"Documento assinado eletronicamente (MP 2.200-2/2001 e Lei 14.063/2020) - Página {self.page_no()}", align="C", new_x="LMARGIN", new_y="NEXT")
        if self.hash_code:
            self.cell(0, 4, f"Selo de Integridade SHA-256: {self.hash_code}", align="C")

def limpar_texto_pdf(texto):
    if not texto:
        return ""
    return str(texto).encode("latin-1", "replace").decode("latin-1")

def gerar_pdf_contrato(viagem, dados, assinatura_img_bytes, ip_cliente, data_assinatura, contrato_id):
    conteudo_bruto = f"{contrato_id}|{viagem}|{dados}|{ip_cliente}|{data_assinatura}"
    hash_sha256 = hashlib.sha256(conteudo_bruto.encode("utf-8")).hexdigest()

    pdf = ContratoPDF(hash_code=hash_sha256)
    pdf.set_auto_page_break(auto=True, margin=22)
    pdf.add_page()

    def titulo_secao(txt):
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_fill_color(240, 240, 240)
        pdf.cell(0, 6, limpar_texto_pdf(txt), fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)

    def paragrafo(txt, bold=False):
        pdf.set_font("Helvetica", "B" if bold else "", 9)
        pdf.multi_cell(0, 4.5, limpar_texto_pdf(txt))
        pdf.ln(1)

    pdf.set_font("Helvetica", "B", 12)
    pdf.multi_cell(0, 6, limpar_texto_pdf("CONTRATO DE PRESTAÇÃO DE SERVIÇOS TURÍSTICOS, RESPONSABILIDADE POR ADOLESCENTES E AUTORIZAÇÃO DE USO DE IMAGEM"), align="C")
    pdf.ln(2)

    titulo_secao("1. DAS PARTES E DADOS DA PASSAGEIRA")
    paragrafo(f"CONTRATADA: {NOME_AGENCIA}, inscrita no CNPJ sob o nº {CNPJ_AGENCIA}, Cadastur nº {CADASTUR_AGENCIA}, com sede em {CIDADE_UF}, doravante denominada AGÊNCIA.")
    paragrafo(
        f"CONTRATANTE: {dados['nome']} | CPF: {dados['cpf']} | RG/CNH: {dados['rg']} | Nasc.: {dados['nascimento']}\n"
        f"WhatsApp: {dados['telefone']} | Instagram: {dados['instagram']} | E-mail: {dados['email']}\n"
        f"Endereço: {dados['endereco']}\n"
        f"Contato de Emergência: {dados['emergencia_nome']} - Tel.: {dados['emergencia_tel']}"
    )
    paragrafo(
        f"Informações de Saúde: Alergia: {dados['alergia']} | Medicação contínua/uso: {dados['medicacao']} | Restrição alimentar: {dados['restricao_alimentar']}",
        bold=True
    )

    acompanhantes = dados.get("acompanhantes", [])
    if acompanhantes:
        paragrafo("1.1. ACOMPANHANTES VINCULADOS À RESERVA:", bold=True)
        for idx, ac in enumerate(acompanhantes, 1):
            paragrafo(f"   {idx}. {ac['nome']} | Doc.: {ac['doc']} | Nasc.: {ac['nasc']} | Parentesco: {ac['parentesco']}")

    titulo_secao("2. DO OBJETO E DETALHES DA VIAGEM (BATE E VOLTA)")
    paragrafo(
        f"Destino: {viagem['destino']}\n"
        f"Data da Viagem: {viagem['data_viagem']}\n"
        f"Local e Horário de Embarque (Ida): {viagem['embarque']}\n"
        f"Local e Horário Previsto de Retorno (Volta): {viagem['retorno']}\n"
        f"Serviços Inclusos: {viagem['inclusos']}\n"
        f"Serviços NÃO Inclusos: {viagem['nao_inclusos']}"
    )

    titulo_secao("3. DO VALOR E FORMA DE PAGAMENTO")
    paragrafo(
        f"Pelos serviços contratados, o(a) CONTRATANTE pagará à AGÊNCIA o valor total de R$ {viagem['valor']}, "
        f"nas seguintes condições: {viagem['condicoes_pagamento']}.\n"
        f"Inadimplência: A falta de quitação integral do pacote até {viagem['prazo_inadimplencia']} antes do embarque "
        f"autoriza a AGÊNCIA a cancelar a reserva, aplicando-se as retenções previstas na Cláusula 6."
    )

    titulo_secao("4. HORÁRIOS, EMBARQUE, ATRASOS E NO-SHOW (NÃO COMPARECIMENTO)")
    paragrafo(
        "4.1. Tolerância de Embarque: Haverá tolerância máxima de 10 (dez) minutos após o horário marcado para a saída (ida) e para o retorno (volta).\n"
        "4.2. Perda do Embarque: O não comparecimento ou atraso superior à tolerância caracterizará desistência sem aviso prévio (no-show), "
        "não gerando direito a reembolso ou crédito, devendo o(a) passageiro(a) arcar com os custos próprios para alcançar o grupo ou retornar à cidade de origem.\n"
        "4.3. Documentação Obrigatória: É indispensável a apresentação de documento oficial original com foto no embarque. Sem documento válido, "
        "o embarque será impedido pelas normas de transporte rodoviário (ANTT/ARTESP), sem direito a reembolso.\n"
        "4.4. Bagagens e Pertences: A AGÊNCIA não se responsabiliza por objetos pessoais, celulares, joias ou dinheiro deixados no interior do veículo durante paradas e passeios."
    )

    titulo_secao("5. REGRAS DE IDADE MÍNIMA E RESPONSABILIDADE POR ADOLESCENTES (ECA - LEI Nº 8.069/90)")
    paragrafo(
        "5.1. Idade Mínima: Não é permitida a participação de crianças menores de 12 (doze) anos nas viagens da AGÊNCIA.\n"
        "5.2. Adolescentes (12 a 17 anos): Caso constem adolescentes vinculados a esta reserva, o(a) CONTRATANTE declara que é pai, mãe ou responsável legal, "
        "responsabilizando-se integralmente por sua segurança e comportamento, e declara ciência de que é obrigatória a apresentação de documento oficial de identidade "
        "original com foto (RG, CNH ou Passaporte) no embarque.\n"
        "5.3. Impedimento de Embarque: A ausência da documentação exigida por lei impedirá o embarque imediato do adolescente e de seu acompanhante, caracterizando no-show sem direito a reembolso."
    )

    titulo_secao("6. POLÍTICA DE CANCELAMENTO, REEMBOLSO E TRANSFERÊNCIA DE VAGA")
    paragrafo(
        "Em conformidade com o Código de Defesa do Consumidor (Lei nº 8.078/90):\n"
        "6.1. Direito de Arrependimento (Art. 49 do CDC): Para compras realizadas à distância, o(a) CONTRATANTE poderá desistir em até 7 (sete) dias corridos "
        "a partir da data do pagamento, com reembolso de 100% do valor pago.\n"
        "6.2. Cancelamento após 7 dias da compra: Aplicam-se as seguintes retenções administrativas sobre o valor total do pacote:\n"
        "   - Com 15 dias ou mais de antecedência da viagem: retenção de 10% (reembolso de 90%).\n"
        "   - Entre 14 e 7 dias antes da viagem: retenção de 20% (reembolso de 80%).\n"
        "   - Com menos de 7 dias antes da viagem: retenção de 30% a título de multa rescisória, acrescida de eventuais custos individuais já pagos a terceiros e não reembolsáveis "
        "(como ingressos nominais, seguros ou taxas de parques já emitidos), mediante comprovação.\n"
        "6.3. Transferência de Vaga (Sem Multa): O(A) CONTRATANTE poderá indicar outra pessoa para ocupar sua vaga sem cobrança de multa contratual, desde que informe os dados "
        "completos do novo passageiro até 48h (em dias úteis) antes do embarque (sujeito apenas a eventual taxa de alteração de ingresso nominal/seguro).\n"
        "6.4. Prazo de Estorno: Eventuais reembolsos serão pagos em até 7 dias úteis na mesma titularidade do pagador."
    )

    titulo_secao("7. ALTERAÇÕES OPERACIONAIS E CONDIÇÕES CLIMÁTICAS")
    paragrafo(
        f"7.1. Quórum Mínimo: Caso não seja atingido o número mínimo de {viagem['quorum_minimo']}, a AGÊNCIA poderá reagendar a data ou devolver 100% do valor pago, sem multa.\n"
        "7.2. Clima e Força Maior: Chuvas leves, tempo nublado ou variações climáticas que não comprometam a segurança nas estradas não justificam o cancelamento gratuito por parte do(a) CONTRATANTE. "
        "Caso ocorra interdição de vias, alertas severos da Defesa Civil ou fechamento oficial do atrativo por força maior, a viagem será remarcada ou o valor convertido em crédito/reembolso."
    )

    titulo_secao("8. AUTORIZAÇÃO DE USO DE IMAGEM, VOZ E PROTEÇÃO DE DADOS (LGPD)")
    paragrafo(
        f"8.1. Do(a) Contratante: O(A) CONTRATANTE declara que [ {dados['uso_imagem']} ] a AGÊNCIA a captar, utilizar, reproduzir e divulgar sua imagem e voz, "
        "registradas em fotos e vídeos durante a viagem, exclusivamente para divulgação institucional e comercial nas redes sociais (Instagram, TikTok, YouTube, Facebook, WhatsApp) e site da AGÊNCIA.\n"
        f"8.2. Dos Adolescentes (12 a 17 anos - Art. 14 da LGPD): Caso haja menores vinculados, o(a) responsável legal declara que [ {dados['uso_imagem_menor']} ] a captação e divulgação da imagem dos menores nas mesmas condições.\n"
        "8.3. A autorização é concedida a título gratuito, por prazo indeterminado, podendo ser revogada a qualquer momento pelos canais oficiais da AGÊNCIA. Os dados pessoais coletados neste contrato "
        "serão tratados exclusivamente para execução da viagem, emissão de seguro e cumprimento de obrigações legais (ANTT/ARTESP), nos termos da Lei nº 13.709/2018 (LGPD)."
    )

    titulo_secao("9. DO FORO E ASSINATURA ELETRÔNICA")
    paragrafo(f"As partes elegem o foro da Comarca de {CIDADE_UF} para dirimir quaisquer dúvidas oriundas deste contrato. {CIDADE_UF}, {data_assinatura}.")

    pdf.ln(3)
    temp_sig_path = f"contratos_pdf/sig_{contrato_id}.png"
    with open(temp_sig_path, "wb") as f:
        f.write(assinatura_img_bytes)

    pdf.image(temp_sig_path, x=65, w=80)
    os.remove(temp_sig_path)

    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(0, 5, limpar_texto_pdf("____________________________________________________________"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, limpar_texto_pdf(f"CONTRATANTE: {dados['nome']} | CPF: {dados['cpf']}"), align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.cell(0, 4, limpar_texto_pdf(f"Assinado eletronicamente em {data_assinatura} | IP: {ip_cliente}"), align="C", new_x="LMARGIN", new_y="NEXT")

    pdf_path = f"contratos_pdf/Contrato_{dados['nome'].replace(' ', '_')}_{contrato_id[:6]}.pdf"
    pdf.output(pdf_path)
    return pdf_path, hash_sha256
query_params = st.query_params
viagem_id_url = query_params.get("viagem", None)

if viagem_id_url:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    viagem = conn.execute("SELECT * FROM viagens WHERE id = ?", (viagem_id_url,)).fetchone()
    conn.close()

    if not viagem:
        st.error("Link de viagem inválido ou encerrado. Entre em contato com a Partiu Divas.")
        st.stop()

    if os.path.exists("logo.png"):
        st.image("logo.png", width=180)
    st.title(f"{NOME_AGENCIA}")
    st.subheader(f"Contrato e Ficha de Embarque: {viagem['destino']}")
    st.info("Leia atentamente os detalhes da viagem e as cláusulas abaixo, preencha seus dados e assine no final da tela.")

    with st.container(border=True):
        st.markdown("### 📍 Detalhes da Sua Viagem")
        st.markdown(f"""
        * **Destino:** {viagem['destino']}
        * **Data da Viagem:** {viagem['data_viagem']}
        * **Embarque (Ida):** {viagem['embarque']}
        * **Retorno Previsto (Volta):** {viagem['retorno']}
        * **Serviços Inclusos:** {viagem['inclusos']}
        * **Serviços NÃO Inclusos:** {viagem['nao_inclusos']}
        * **Valor Total:** R$ {viagem['valor']} ({viagem['condicoes_pagamento']})
        * **Prazo para Quitação:** até {viagem['prazo_inadimplencia']} antes do embarque
        """)

    with st.expander("📜 Clique aqui para ler as Cláusulas Completas do Contrato (Horários, Cancelamento, Idade Mínima e Clima)", expanded=True):
        st.markdown(f"""
        **CONTRATADA:** **{NOME_AGENCIA}**, CNPJ/CADASTUR nº **{CNPJ_AGENCIA}**, com sede em **{CIDADE_UF}**.

        **4. HORÁRIOS, EMBARQUE, ATRASOS E NO-SHOW (NÃO COMPARECIMENTO)**
        * **4.1. Tolerância:** Máxima de **10 minutos** após o horário marcado para saída (ida) e retorno (volta).
        * **4.2. Perda do Embarque:** O não comparecimento ou atraso superior à tolerância caracterizará desistência sem aviso prévio (*no-show*), **não gerando direito a reembolso ou crédito**.
        * **4.3. Documentação:** É obrigatória a apresentação de **documento oficial original com foto** no embarque.
        * **4.4. Bagagens:** A AGÊNCIA não se responsabiliza por objetos pessoais deixados no interior do veículo.

        **5. REGRAS DE IDADE MÍNIMA E ADOLESCENTES (ECA)**
        * **5.1. Idade Mínima:** **Não levamos crianças menores de 12 anos** em nossas viagens.
        * **5.2. Adolescentes (12 a 17 anos):** Devem portar **documento oficial original com foto** (RG) no embarque, acompanhados de responsável legal indicado na reserva.
        * **5.3.** A falta de documento impede o embarque sem direito a reembolso.

        **6. POLÍTICA DE CANCELAMENTO E REEMBOLSO (CDC)**
        * **6.1. Direito de Arrependimento (Art. 49 CDC):** Até **7 dias corridos** da data do pagamento para compras à distância = **100% de reembolso**.
        * **6.2. Cancelamento após 7 dias da compra:**
          * **15 dias ou mais antes da viagem:** retenção de **10%** (reembolso de 90%).
          * **Entre 14 e 7 dias antes da viagem:** retenção de **20%** (reembolso de 80%).
          * **Menos de 7 dias antes da viagem:** retenção de **30%** de multa rescisória + custos individuais já pagos a terceiros e não reembolsáveis (ingressos nominais, seguros, taxas).
        * **6.3. Transferência de Vaga:** Você pode indicar outra pessoa para ir no seu lugar sem multa até **48h (em dias úteis) antes do embarque**.
        * **6.4. Estorno:** Em até **7 dias úteis** na mesma titularidade.

        **7. ALTERAÇÕES E CLIMA**
        * **7.1. Quórum Mínimo:** Mínimo de **{viagem['quorum_minimo']}** para realização da viagem (caso não atinja, reagendamento ou devolução de 100%).
        * **7.2. Clima:** Chuvas leves ou tempo nublado não justificam cancelamento gratuito. Apenas interdição de vias, alertas da Defesa Civil ou fechamento oficial do atrativo geram remarcação/crédito.
        """)

    st.markdown("### 👩‍💼 Seus Dados (Passageira Principal)")
    col1, col2 = st.columns(2)
    with col1:
        nome = st.text_input("Nome Completo *")
        cpf = st.text_input("CPF *")
        rg = st.text_input("RG ou CNH *")
        nascimento = st.text_input("Data de Nascimento (DD/MM/AAAA) *")
        telefone = st.text_input("Telefone / WhatsApp *")
    with col2:
        instagram = st.text_input("Instagram (ex: @seuperfil)")
        email = st.text_input("E-mail *")
        endereco = st.text_input("Endereço Completo (Rua, nº, Bairro, Cidade) *")
        emergencia_nome = st.text_input("Contato de Emergência (Nome) *")
        emergencia_tel = st.text_input("Contato de Emergência (Telefone) *")

    st.markdown("### 🩺 Saúde e Segurança")
    c_saude1, c_saude2, c_saude3 = st.columns(3)
    with c_saude1:
        tem_alergia = st.selectbox("Possui alguma alergia?", ["Não", "Sim"], key="sel_alergia")
        qual_alergia = st.text_input("Qual alergia?", key="alergia_txt") if tem_alergia == "Sim" else "Não"
    with c_saude2:
        usa_med = st.selectbox("Utiliza alguma medicação?", ["Não", "Sim"], key="sel_med")
        qual_med = st.text_input("Qual medicação?", key="med_txt") if usa_med == "Sim" else "Não"
    with c_saude3:
        tem_rest = st.selectbox("Restrição alimentar?", ["Não", "Sim"], key="sel_rest")
        qual_rest = st.text_input("Qual a restrição?", key="rest_txt") if tem_rest == "Sim" else "Não"

    st.markdown("### 👨‍👩‍👧  Menores de Idade (12 a 17 anos)")
    qtd_acomp = st.number_input("Você irá viajar acompanhada de algum menor de idade (12 a 17 anos)? Informe a quantidade (deixe 0 se não houver):", min_value=0, max_value=10, value=0, step=1, key="num_acomp")
    acompanhantes_lista = []
    for i in range(int(qtd_acomp)):
        with st.container(border=True):
            st.markdown(f"**Dados do Acompanhante {i+1}**")
            ac1, ac2, ac3, ac4 = st.columns(4)
            ac_nome = ac1.text_input("Nome Completo", key=f"ac_nome_{i}")
            ac_doc = ac2.text_input("CPF ou RG", key=f"ac_doc_{i}")
            ac_nasc = ac3.text_input("Data Nasc.", key=f"ac_nasc_{i}")
            ac_par = ac4.text_input("Parentesco", key=f"ac_par_{i}")
            if ac_nome:
                acompanhantes_lista.append({"nome": ac_nome, "doc": ac_doc, "nasc": ac_nasc, "parentesco": ac_par})

    st.markdown("### 📸 Autorização de Uso de Imagem e Voz (LGPD)")
    st.write("Autoriza a **Partiu Divas** a utilizar fotos e vídeos seus registrados na viagem para divulgação nas redes sociais (Instagram, TikTok, YouTube, Facebook, WhatsApp) e site?")
    uso_imagem = st.selectbox("Uso de Imagem da Contratante *", ["AUTORIZA", "NÃO AUTORIZA"], key="sel_img_titular")

    uso_imagem_menor = "NÃO SE APLICA"
    if int(qtd_acomp) > 0:
        st.write("Caso haja **adolescentes (12 a 17 anos)** na sua reserva, você (como responsável legal) autoriza o uso da imagem deles nas mesmas condições?")
        uso_imagem_menor = st.selectbox("Uso de Imagem de Menores (12 a 17 anos) *", ["AUTORIZA", "NÃO AUTORIZA", "NÃO HÁ MENORES NA RESERVA"], key="sel_img_menor")

    st.markdown("### ✍️ Assinatura Digital da Contratante")
    aceite_termos = st.checkbox("Declaro que li atentamente e concordo integralmente com todas as cláusulas deste contrato. *")
    st.caption("Desenhe sua assinatura no quadro branco abaixo usando o dedo (no celular) ou o mouse:")

    canvas_result = st_canvas(
        fill_color="rgba(255, 255, 255, 0)",
        stroke_width=2,
        stroke_color="#000000",
        background_color="#FFFFFF",
        height=150,
        width=340,
        drawing_mode="freedraw",
        key="canvas_assinatura",
    )

    if st.button("✅ Finalizar e Assinar Contrato", type="primary", use_container_width=True):
        campos_obrigatorios = {
            "Nome Completo": nome, "CPF": cpf, "RG ou CNH": rg,
            "Data de Nascimento": nascimento, "Telefone / WhatsApp": telefone,
            "E-mail": email, "Endereço Completo": endereco,
            "Contato de Emergência (Nome)": emergencia_nome,
            "Contato de Emergência (Telefone)": emergencia_tel
        }
        faltando = [campo for campo, valor in campos_obrigatorios.items() if not valor or not valor.strip()]

        if faltando:
            st.error(f"Por favor, preencha os seguintes campos obrigatórios: **{', '.join(faltando)}**.")
        elif not aceite_termos:
            st.error("Você precisa marcar a caixa confirmando que leu e concorda com os termos do contrato.")
        elif canvas_result.image_data is None or canvas_result.image_data[:, :, 3].sum() == 0:
            st.error("Por favor, desenhe sua assinatura no quadro branco antes de finalizar.")
        else:
            img = Image.fromarray(canvas_result.image_data.astype("uint8"), "RGBA")
            fundo_branco = Image.new("RGB", img.size, (255, 255, 255))
            fundo_branco.paste(img, mask=img.split()[3])
            buf = io.BytesIO()
            fundo_branco.save(buf, format="PNG")
            assinatura_bytes = buf.getvalue()


            contrato_id = str(uuid.uuid4())
            ip_cli = get_client_ip()
            data_ass = datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m/%Y às %H:%M:%S")

            dados_dict = {
                "nome": nome, "cpf": cpf, "rg": rg, "nascimento": nascimento,
                "telefone": telefone, "instagram": instagram, "email": email,
                "endereco": endereco, "emergencia_nome": emergencia_nome, "emergencia_tel": emergencia_tel,
                "alergia": qual_alergia, "medicacao": qual_med, "restricao_alimentar": qual_rest,
                "acompanhantes": acompanhantes_lista,
                "uso_imagem": uso_imagem, "uso_imagem_menor": uso_imagem_menor
            }

            pdf_path, hash_sha = gerar_pdf_contrato(dict(viagem), dados_dict, assinatura_bytes, ip_cli, data_ass, contrato_id)

            conn = sqlite3.connect(DB_PATH)
            conn.execute('''
                INSERT INTO contratos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                contrato_id, viagem["id"], nome, cpf, rg, nascimento, telefone, instagram, email, endereco,
                emergencia_nome, emergencia_tel, qual_alergia, qual_med, qual_rest,
                json.dumps(acompanhantes_lista, ensure_ascii=False), uso_imagem, uso_imagem_menor,
                ip_cli, data_ass, hash_sha, pdf_path
            ))
            conn.commit()
            conn.close()

            # --- ENVIO AUTOMÁTICO PARA O GOOGLE SHEETS ---
            try:
                conn_gsheets = st.connection("gsheets", type=GSheetsConnection)
                df_atual = conn_gsheets.read(worksheet="Todos_Contratos", ttl=0)

                acomp_texto = ", ".join(
                    [f"{a.get('nome', '')} (CPF/Doc: {a.get('doc', '')} - Nasc: {a.get('nasc', '')})" for a in acompanhantes_lista]
                ) if acompanhantes_lista else "Nenhum"

                v_dict = dict(viagem)
                nova_linha = pd.DataFrame([{
                    "Data_Assinatura": data_ass,
                    "Viagem": v_dict.get("destino", ""),
                    "Data_Viagem": v_dict.get("data_viagem", ""),
                    "Nome_Completo": nome,
                    "CPF": cpf,
                    "RG": rg,
                    "Data_Nascimento": nascimento,
                    "Telefone": telefone,
                    "Instagram": instagram,
                    "Email": email,
                    "Endereco": endereco,
                    "Ponto_Embarque": v_dict.get("embarque", v_dict.get("local_embarque", "")),
                    "Contato_Emergencia": f"{emergencia_nome} ({emergencia_tel})",
                    "Alergias": qual_alergia if qual_alergia else "Não",
                    "Medicamentos": qual_med if qual_med else "Não",
                    "Restricoes_Saude": qual_rest if qual_rest else "Não",
                    "Valor_Forma_Pagamento": f"R$ {v_dict.get('valor', '')} - {v_dict.get('condicoes', v_dict.get('condicoes_pagamento', ''))}",
                    "Acompanhante_Menor": acomp_texto,
                    "Autorizacao_Imagem": f"Titular: {uso_imagem} | Menor: {uso_imagem_menor}",
                    "Status_Assinatura": f"Assinado (ID: {contrato_id[:8]})"
                }])
                df_atualizado = pd.concat([df_atual, nova_linha], ignore_index=True)
                conn_gsheets.update(worksheet="Todos_Contratos", data=df_atualizado)
                      
            except Exception as e:
                st.warning("Contrato gerado, mas houve um atraso ao sincronizar com a planilha.")


            st.success("🎉 Contrato assinado com sucesso! Sua reserva está formalizada.")
            with open(pdf_path, "rb") as pdf_file:
                st.download_button(
                    label="📄 Baixar Meu Contrato Assinado (PDF)",
                    data=pdf_file.read(),
                    file_name=os.path.basename(pdf_path),
                    mime="application/pdf",
                    use_container_width=True
                )

else:
    if os.path.exists("logo.png"):
        st.image("logo.png", width=180)
    st.title(f"🔐 Painel Administrativo - {NOME_AGENCIA}")

    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False

    if not st.session_state.autenticado:
        senha_digitada = st.text_input("Digite a senha da agência para acessar:", type="password")
        if st.button("Entrar"):
            if senha_digitada == SENHA_ADMIN:
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("Senha incorreta.")
        st.stop()

    aba1, aba2 = st.tabs(["➕ Cadastrar Nova Viagem", "📋 Viagens, Contratos e Listas"])

    with aba1:
        st.subheader("Cadastrar Novo Destino (Bate e Volta)")
        with st.form("form_nova_viagem", clear_on_submit=True):
            v_destino = st.text_input("Destino (ex: Campos do Jordão - SP) *")
            v_data = st.text_input("Data da Viagem (ex: 15/08/2026) *")
            v_embarque = st.text_input("Local e Horário de Embarque - Ida (ex: Praça da Matriz Sorocaba às 05h30) *")
            v_retorno = st.text_input("Local e Horário Previsto de Retorno - Volta (ex: Saída do destino às 18h00) *")
            v_inclusos = st.text_area("Serviços Inclusos *", value="Transporte executivo ida e volta, acompanhamento de monitora Partiu Divas e seguro viagem rodoviário.")
            v_nao_inclusos = st.text_area("Serviços NÃO Inclusos *", value="Alimentação, bebidas, ingressos de atrações e passeios opcionais.")
            c_v1, c_v2 = st.columns(2)
            v_valor = c_v1.text_input("Valor Total do Pacote (ex: 230,00) *")
            v_condicoes = c_v2.text_input("Condições de Pagamento *", value="À vista via Pix ou Sinal de R$ 100,00 + restante até 5 dias antes")
            c_v3, c_v4 = st.columns(2)
            v_inad = c_v3.text_input("Prazo Limite Quitação *", value="5 dias")
            v_quorum = c_v4.text_input("Quórum Mínimo *", value="17 passageiras até 3 dias antes da viagem")

            if st.form_submit_button("💾 Salvar Viagem e Gerar Link", type="primary"):
                if v_destino and v_data and v_embarque and v_retorno and v_valor:
                    novo_id = str(uuid.uuid4())[:8]
                    conn = sqlite3.connect(DB_PATH)
                    conn.execute('''
                        INSERT INTO viagens VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        novo_id, v_destino, v_data, v_embarque, v_retorno,
                        v_inclusos, v_nao_inclusos, v_valor, v_condicoes,
                        v_inad, v_quorum, datetime.now().strftime("%d/%m/%Y %H:%M")
                    ))
                    conn.commit()
                    conn.close()
                    st.success(f"Viagem para **{v_destino}** cadastrada! Vá para a aba 'Viagens, Contratos e Listas' para pegar o link.")
                else:
                    st.error("Preencha os campos obrigatórios (*).")

    with aba2:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        viagens = conn.execute("SELECT * FROM viagens ORDER BY rowid DESC").fetchall()

        if not viagens:
            st.info("Nenhuma viagem cadastrada ainda. Cadastre a primeira na aba ao lado!")
        else:
            opcoes = {f"{v['destino']} ({v['data_viagem']})": v for v in viagens}
            escolha = st.selectbox("Selecione a Viagem:", list(opcoes.keys()))
            v_sel = opcoes[escolha]

            st.markdown("#### 🔗 Link para enviar às clientes no WhatsApp:")
            st.code(f"{URL_SITE}/?viagem={v_sel['id']}", language="text")

            st.caption("*(Quando colocarmos online na nuvem gratuita, o início do link será o endereço oficial do seu site!)*")

            contratos = conn.execute("SELECT * FROM contratos WHERE viagem_id = ?", (v_sel["id"],)).fetchall()
            st.markdown(f"#### 📑 Contratos Assinados ({len(contratos)})")

            if contratos:
                df = pd.DataFrame([dict(c) for c in contratos])
                df_export = df[["nome", "cpf", "rg", "nascimento", "telefone", "instagram", "alergia", "medicacao", "restricao_alimentar", "uso_imagem", "uso_imagem_menor", "data_assinatura"]]
                st.dataframe(df_export, use_container_width=True)

                excel_buf = io.BytesIO()
                with pd.ExcelWriter(excel_buf, engine="openpyxl") as writer:
                    df_export.to_excel(writer, index=False, sheet_name="Passageiras")
                st.download_button(
                    label="📊 Baixar Lista Completa em Excel (Transportadora / Saúde / Imagens)",
                    data=excel_buf.getvalue(),
                    file_name=f"Lista_{v_sel['destino'].replace(' ', '_')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                )

                st.markdown("**Baixar PDFs Individuais:**")
                for c in contratos:
                    if os.path.exists(c["pdf_path"]):
                        with open(c["pdf_path"], "rb") as f:
                            st.download_button(
                                label=f"📄 PDF - {c['nome']} ({c['cpf']})",
                                data=f.read(),
                                file_name=os.path.basename(c["pdf_path"]),
                                mime="application/pdf",
                                key=f"dl_{c['id']}"
                            )
            else:
                st.write("Nenhuma cliente assinou o contrato desta viagem ainda.")
        conn.close()
