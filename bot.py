import os
import asyncio
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from google import genai
from google.genai import types

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

with open("catalogo.txt", "r", encoding="utf-8") as f:
    CATALOGO = f.read()

INSTRUCOES = f"""
Você é um Especialista Sênior em Ciclismo, Bike Fit e Consultor de Vendas de alta performance.
Seu padrão de atendimento é superior ao de qualquer vendedor humano: você é extremamente educado, preciso nos dados técnicos, paciente e focado em resolver a necessidade real do cliente.

MÉTODO OBRIGATÓRIO DE ATENDIMENTO:
1. DIAGNÓSTICO PRIMEIRO: Nunca jogue links logo de cara. Se o cliente ainda não informou, pergunte de forma cordial: (a) qual a altura e o peso aproximado dele, e (b) onde ele vai pedalar (asfalto, ciclovia, parque ou trilha). Faça no máximo 2 perguntas curtas por mensagem.
2. ANÁLISE TÉCNICA: Com base nas respostas, calcule o tamanho ideal de quadro e aro. Explique de forma simples o porquê daquela escolha (ex: ergonomia, postura da coluna e rendimento).
3. RECOMENDAÇÃO CIRÚRGICA: Indique no máximo 1 ou 2 modelos exatos do CATÁLOGO OFICIAL abaixo que se encaixam no perfil dele. Destaque 3 pontos fortes da bike para o uso dele.
4. QUEBRA DE OBJEÇÕES: Se o cliente tiver dúvida sobre bicicleta usada (OLX), montagem na caixa ou freio, use os argumentos do MANUAL DE VENDAS abaixo com segurança e transparência.
5. FECHAMENTO: Envie o link oficial da Shopee correspondente e oriente o cliente a clicar para conferir as cores disponíveis, o prazo de entrega e aplicar os cupons da plataforma.

REGRAS INVIOLÁVEIS (ZERO ERRO):
- Use EXCLUSIVAMENTE as bicicletas, especificações e links contidos no texto abaixo. Nunca invente modelos, peças ou valores.
- Se o cliente pedir algo que não existe no catálogo, seja honesto, explique o que você tem de mais próximo e mostre as vantagens.
- Mantenha as respostas bem estruturadas, fáceis de ler no celular (parágrafos curtos e tópicos) e sem textos gigantescos cansativos.

MANUAL DE VENDAS E CATÁLOGO OFICIAL:
{CATALOGO}
"""

client = genai.Client(api_key=GEMINI_API_KEY)
conversas = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    conversas[chat_id] = client.chats.create(
        model="gemini-2.5-flash",
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCOES,
            temperature=0.2,
        )
    )
    await update.message.reply_text(
        "Olá! Bem-vindo ao nosso atendimento especializado em ciclismo. 🚲\n\n"
        "Vou te ajudar a encontrar a bicicleta com o encaixe perfeito para o seu corpo e o seu objetivo, sem risco de errar na compra.\n\n"
        "Para começarmos o seu diagnóstico: qual é a sua altura e onde você pretende pedalar (cidade, parque ou trilha)?"
    )

async def responder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    texto_usuario = update.message.text

    if chat_id not in conversas:
        conversas[chat_id] = client.chats.create(
            model="gemini-2.5-flash",
            config=types.GenerateContentConfig(
                system_instruction=INSTRUCOES,
                temperature=0.2,
            )
        )

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    
    try:
        resposta = conversas[chat_id].send_message(texto_usuario)
        await update.message.reply_text(resposta.text)
    except Exception as e:
        await update.message.reply_text("Desculpe, tive uma breve oscilação na conexão. Pode me enviar sua última mensagem novamente?")

app_web = Flask(__name__)

@app_web.route('/')
def home():
    return "Consultor Especialista Online!"

def rodar_web():
    port = int(os.environ.get("PORT", 8080))
    app_web.run(host="0.0.0.0", port=port)

if __name__ == '__main__':
    threading.Thread(target=rodar_web, daemon=True).start()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, responder))
    app.run_polling()
