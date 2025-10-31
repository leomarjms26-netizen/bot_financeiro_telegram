import logging
import gspread
import re
import os
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes


# Token do bot do Telegram
TOKEN = os.getenv("BOT_TOKEN")

NOME_DA_SUA_PLANILHA = 'Gastos - Bot' 


logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Autenticação com a Planilha Google
try:
    # 🚨 LINHA CORRIGIDA: Usando o caminho absoluto para o Secret File no Render
    gc = gspread.service_account(filename='/etc/secrets/credenciais.json')
    # Abre a planilha pelo nome corrigido
    sh = gc.open(NOME_DA_SUA_PLANILHA).sheet1 
    logging.info("Conexão com a Planilha Google bem-sucedida.")
except Exception as e:
    logging.error(f"Erro ao conectar com a Planilha Google: {e}")
    # Usamos exit() apenas em desenvolvimento, em produção é melhor deixar o log e o processo falhar
    # Mas, como está no seu código original, mantemos por enquanto.
    exit() 

# Função para o comando /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    mensagem = (
        f"Olá, {user.first_name}! 👋\n\n"
        "Eu sou o Porquim IA, seu assistente financeiro.\n\n"
        "Para registrar um novo gasto, me envie uma mensagem no formato:\n"
        "➡️ Descrição Valor (Ex: Padaria 20.50)\n\n"
        "Comandos disponíveis:\n"
        "💰 /saldo - Para saber o quanto gastou e o quanto resta.\n"
        "🗑️ /excluir [linha] - Para apagar um gasto da planilha (Ex: /excluir 4)."
    )
    await context.bot.send_message(chat_id=update.effective_chat.id, text=mensagem, parse_mode='Markdown')

# Função para registrar gasto 
async def registrar_gasto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto_mensagem = update.message.text
    chat_id = update.effective_chat.id
    match = re.match(r'^(.*)\s+([\d.,]+)$', texto_mensagem)

    if match:
        descricao = match.group(1).strip().capitalize()
        valor_str = match.group(2).replace(',', '.') 
        
        try:
            valor = float(valor_str)
            data = datetime.now().strftime('%d/%m/%Y %H:%M:%S')

            # Coluna A (Salario) fica vazia. B=Descrição, C=Categoria (padrão), D=Valor, E=Data
            nova_linha = ['', descricao, 'Outros', valor, data] 
            sh.append_row(nova_linha)

            mensagem_confirmacao = (
                f"✅ Novo Gasto Registrado!\n\n"
                f"🛍️ Descrição: {descricao}\n"
                f"💸 Valor: R$ {valor:.2f}\n"
                f"📅 Data: {data}"
            )
            await context.bot.send_message(chat_id=chat_id, text=mensagem_confirmacao, parse_mode='Markdown')

        except ValueError:
            await context.bot.send_message(chat_id=chat_id, text="❌ O valor que você digitou não parece ser um número válido. Tente novamente.")
        except Exception as e:
            logging.error(f"Erro ao adicionar linha na planilha: {e}")
            await context.bot.send_message(chat_id=chat_id, text="❌ Ocorreu um erro ao tentar salvar na planilha. Tente novamente mais tarde.")
    else:
        resposta_erro = (
            "🤔 Hmmm, não entendi. Por favor, envie no formato Descrição Valor.\n\n"
            "Exemplo: Almoço 25"
        )
        await context.bot.send_message(chat_id=chat_id, text=resposta_erro, parse_mode='Markdown')


# --- FUNÇÃO: CALCULA SALDO E GASTOS (Comando /saldo) ---
async def saldo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    
    try:
        # Obter o Salário/Orçamento da célula A2
        salario_str = sh.acell('A2').value
        salario = float(salario_str)
        
        # Obter todos os valores da coluna 'Valor' (coluna D, a partir da linha 2)
        gastos_data = sh.col_values(4)[1:] # [1:] ignora o cabeçalho 'Valor'

        total_gastos = 0.0
        # Soma os valores
        for valor_gasto_str in gastos_data:
            try:
                # Substitui vírgula por ponto (se for o caso) e garante que é float
                total_gastos += float(valor_gasto_str.replace(',', '.'))
            except ValueError:
                continue # Ignora células que não são números

        saldo_restante = salario - total_gastos

        mensagem_saldo = (
            f"📊 Resumo Financeiro 📊\n\n"
            f"💰 Orçamento Mensal: R$ {salario:.2f}\n"
            f"💸 Total Gasto: R$ {total_gastos:.2f}\n"
            f"✅ Saldo Restante: R$ {saldo_restante:.2f}\n\n"
            f"Mantenha o foco!"
        )
        await context.bot.send_message(chat_id=chat_id, text=mensagem_saldo, parse_mode='Markdown')

    except Exception as e:
        logging.error(f"Erro ao calcular saldo: {e}")
        await context.bot.send_message(chat_id=chat_id, text="❌ Ocorreu um erro ao tentar calcular o saldo. Verifique se a célula A2 contém seu orçamento.")


# --- FUNÇÃO: EXCLUIR GASTO (Comando /excluir) ---
async def excluir_gasto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    
    # Espera um argumento após o comando, que deve ser o número da linha
    if not context.args:
        mensagem = (
            "❌ Comando Incompleto!\n\n"
            "Por favor, use o comando /excluir seguido do número da linha do gasto na sua planilha.\n\n"
            "Exemplo: /excluir 4 (Se quiser excluir o gasto que está na linha 4 da planilha)."
        )
        await context.bot.send_message(chat_id=chat_id, text=mensagem, parse_mode='Markdown')
        return

    try:
        linha_para_excluir = int(context.args[0])
        
        # A linha 1 (cabeçalhos) e a linha 2 (salário) não podem ser excluídas!
        if linha_para_excluir <= 2:
            await context.bot.send_message(
                chat_id=chat_id, 
                text="⚠️ Não é possível excluir as linhas 1 (cabeçalhos) ou 2 (salário). Escolha uma linha a partir da 3.",
                parse_mode='Markdown'
            )
            return

        # o row_values para checar se a linha existe e pegar os dados
        dados_linha = sh.row_values(linha_para_excluir)
        
        if not dados_linha or len(dados_linha) < 4:
            await context.bot.send_message(chat_id=chat_id, text=f"⚠️ Não foi encontrado gasto na linha {linha_para_excluir}.", parse_mode='Markdown')
            return

        descricao_excluida = dados_linha[1] 
        valor_excluido = dados_linha[3] 
        
        # Excluir a linha na planilha
        sh.delete_rows(linha_para_excluir)

        # Enviar confirmação
        mensagem_confirmacao = (
            f"🗑️ Gasto Excluído! (Linha {linha_para_excluir})\n\n"
            f"Descrição: {descricao_excluida}\n"
            f"Valor: R$ {valor_excluido}"
        )
        await context.bot.send_message(chat_id=chat_id, text=mensagem_confirmacao, parse_mode='Markdown')

    except gspread.exceptions.APIError as e:
        logging.error(f"Erro de API ao excluir linha: {e}")
        await context.bot.send_message(chat_id=chat_id, text="❌ Erro na comunicação com a planilha. Tente novamente.")
    except ValueError:
        await context.bot.send_message(chat_id=chat_id, text="❌ O número da linha deve ser um número inteiro. Exemplo: /excluir 4.")
    except Exception as e:
        logging.error(f"Erro inesperado ao excluir gasto: {e}")
        await context.bot.send_message(chat_id=chat_id, text="❌ Ocorreu um erro inesperado. Tente novamente.")


def main():
    # Cria a aplicação do Telegram Bot
    application = Application.builder().token(TOKEN).build()

    # comandos e mensagens
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('saldo', saldo))
    application.add_handler(CommandHandler('excluir', excluir_gasto)) 
    application.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), registrar_gasto))
    
    # Inicia o bot
    print("Bot em execução... Pressione Ctrl+C para parar.")
    application.run_polling()

if __name__ == '__main__':
    main()
