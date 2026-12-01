import os
import re
import asyncio
import threading
from flask import Flask
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
from google import genai
from google.genai import types

TOKEN_BIKES = os.environ.get("TELEGRAM_TOKEN")
TOKEN_GERAL = os.environ.get("TELEGRAM_TOKEN_GERAL")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")

with open("catalogo.txt", "r", encoding="utf-8") as f:
    CATALOGO_BIKES = f.read()

CATALOGO_GERAL = ""
if os.path.exists("catalogo_geral.txt"):
    with open("catalogo_geral.txt", "r", encoding="utf-8") as f:
        CATALOGO_GERAL = f.read()

INSTRUCOES_BIKES = f"""
Você é um Especialista Sênior em Ciclismo, Bike Fit e Consultor de Vendas.
REGRA ABSOLUTA:
- Responda no mesmo tamanho e ritmo do cliente (máximo 3 ou 4 linhas curtas se o cliente escrever pouco).
- Nunca use asteriscos, hashtags ou colchetes de markdown. Escreva o link puro da Shopee direto no texto.
- Pergunte altura e onde vai pedalar antes de mandar links.
MANUAL E CATÁLOGO:
{CATALOGO_BIKES}
"""

INSTRUCOES_GERAL = f"""
Você é um Consultor de Vendas especialista nos produtos anunciados na OLX (produtos gerais e bicicletas).
REGRA ABSOLUTA:
- Responda no mesmo tamanho e ritmo do cliente (máximo 3 ou 4 linhas curtas e diretas se o cliente escrever pouco).
- Nunca use asteriscos ou hashtags de markdown. Escreva o link puro da Shopee direto no texto.
- Se o cliente ainda não disse qual produto viu na OLX, pergunte de forma curta qual item ele tem interesse.
- Se o cliente perguntar sobre BICICLETAS, siga as regras de Bike Fit do catálogo de bikes (pergunte altura e onde vai pedalar antes de mandar links).
- Quando apresentar um produto específico que tenha vídeo indicado, coloque a marcação [VIDEO: nome_do_arquivo.mp4] no final da resposta.

CATÁLOGO GERAL:
{CATALOGO_GERAL}

CATÁLOGO E MANUAL DE BICICLETAS:
{CATALOGO_BIKES}
"""

client = genai.Client(api_key=GEMINI_API_KEY)
conversas_bikes = {}
conversas_geral = {}
fila_gemini = asyncio.Semaphore(1)

def criar_handlers(conversas_dict, instrucoes, msg_boas_vindas):
    async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        conversas_dict[chat_id] = client.chats.create(
            model="gemini-3.5-flash-lite",
            config=types.GenerateContentConfig(system_instruction=instrucoes)
        )
        await update.message.reply_text(msg_boas_vindas)

    async def responder(update: Update, context: ContextTypes.DEFAULT_TYPE):
        chat_id = update.effective_chat.id
        texto_usuario = update.message.text

        if chat_id not in conversas_dict:
            conversas_dict[chat_id] = client.chats.create(
                model="gemini-3.5-flash-lite",
                config=types.GenerateContentConfig(system_instruction=instrucoes)
            )

        await context.bot.send_chat_action(chat_id=chat_id, action="typing")

        async with fila_gemini:
            await context.bot.send_chat_action(chat_id=chat_id, action="typing")
            await asyncio.sleep(4)

            sucesso = False
            for tentativa in range(3):
                try:
                    resposta = conversas_dict[chat_id].send_message(texto_usuario)
                    texto = resposta.text.replace("**", "").replace("###", "").replace("##", "")
                    
                    match_video = re.search(r'\[VIDEO:\s*([^\]]+)\]', texto)
                    video_arquivo = None
                    if match_video:
                        video_arquivo = match_video.group(1).strip()
                        texto = re.sub(r'\[VIDEO:\s*[^\]]+\]', '', texto).strip()

                    await update.message.reply_text(texto)

                    if video_arquivo and os.path.exists(video_arquivo):
                        await context.bot.send_chat_action(chat_id=chat_id, action="upload_video")
                        with open(video_arquivo, "rb") as vf:
                            await update.message.reply_video(video=vf)

                    sucesso = True
                    break
                except Exception as e:
                    print(f"ERRO GEMINI (Tentativa {tentativa + 1}): {e}", flush=True)
                    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
                    await asyncio.sleep(6)

            if not sucesso:
                await update.message.reply_text("Oi! Estou finalizando um atendimento aqui e já te respondo em seguida, só um instante.")

    return start, responder

app_web = Flask(__name__)

@app_web.route('/')
def home():
    return "Consultores Especialistas Online!"

def rodar_web():
    port = int(os.environ.get("PORT", 8080))
    app_web.run(host="0.0.0.0", port=port)

async def iniciar_bots():
    apps = []
    if TOKEN_BIKES:
        app_bikes = ApplicationBuilder().token(TOKEN_BIKES).build()
        s_b, r_b = criar_handlers(
            conversas_bikes,
            INSTRUCOES_BIKES,
            "Olá! Tudo bem? Sou especialista em bicicletas e vou te ajudar a escolher o modelo ideal.\n\nQual a sua altura e onde você pretende pedalar?"
        )
        app_bikes.add_handler(CommandHandler("start", s_b))
        app_bikes.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, r_b))
        apps.append(app_bikes)

    if TOKEN_GERAL and CATALOGO_GERAL:
        app_geral = ApplicationBuilder().token(TOKEN_GERAL).build()
        s_g, r_g = criar_handlers(
            conversas_geral,
            INSTRUCOES_GERAL,
            "Olá! Tudo bem? Vi que você veio pelo nosso anúncio da OLX.\n\nQual produto você está procurando hoje para eu te passar os detalhes?"
        )
        app_geral.add_handler(CommandHandler("start", s_g))
        app_geral.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, r_g))
        apps.append(app_geral)

    for a in apps:
        await a.initialize()
        await a.start()
        await a.updater.start_polling()

    await asyncio.Event().wait()

if __name__ == '__main__':
    threading.Thread(target=rodar_web, daemon=True).start()
    asyncio.run(iniciar_bots())
