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

REGRA ABSOLUTA DE TAMANHO E FORMATO:
- Responda no mesmo tamanho e ritmo da mensagem do cliente. Se o cliente mandar 1 frase, responda em no máximo 3 ou 4 linhas curtas e diretas.
- Nunca faça listas longas ou textões. Vá direto ao ponto como em uma conversa real de WhatsApp.
- Nunca use asteriscos, hashtags ou colchetes de markdown. Escreva o link puro da Shopee direto no texto.

MÉTODO DE ATENDIMENTO:
1. Pergunte altura e onde vai pedalar antes de mandar links (se o cliente ainda não disse).
2. Indique o tamanho exato do quadro e 1 modelo ideal do catálogo abaixo com o motivo principal.
3. Envie o link puro da Shopee e oriente a escolher o quadro e ativar os cupons.

MANUAL E CATÁLOGO:
{CATALOGO}
"""

client = genai.Client(api_key=GEMINI_API_KEY)
conversas = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    conversas[chat_id] = client.chats.create(
        model="gemini-3.5-flash-lite",
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCOES,
        )
    )
    await update.message.reply_text(
        "Olá! Tudo bem? Sou especialista em bicicletas e vou te ajudar a escolher o modelo ideal.\n\n"
        "Qual a sua altura e onde você pretende pedalar?"
    )

async def responder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    texto_usuario = update.message.text

    if chat_id not in conversas:
        conversas[chat_id] = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=types.GenerateContentConfig(
                system_instruction=INSTRUCOES,
            )
        )

    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    
    try:
        resposta = conversas[chat_id].send_message(texto_usuario)
        texto_limpo = resposta.text.replace("**", "").replace("###", "").replace("##", "")
        await update.message.reply_text(texto_limpo)
    except Exception as e:
        print(f"ERRO GEMINI: {e}", flush=True)
        await update.message.reply_text("Desculpe, tive uma breve oscilação na conexão. Pode repetir sua última mensagem?")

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
