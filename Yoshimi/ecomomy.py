import discord
from discord.ext import commands, tasks
from discord import app_commands, ui
import json
import os
from datetime import datetime, timedelta
from PIL import Image, ImageDraw, ImageFont
import io

# ---------------- Настройки ----------------
TOKEN = os.getenv("DISCORD_TOKEN")
CURRENCY = "🤍"
SHOP_ROLES = {
    "愛はヨシミ": 1000,
    "𝐬𝐢𝐠𝐚𝐫𝐞𝐭𝐭𝐞𝐬 𝐚𝐟𝐭𝐞𝐫 𝐬𝐞𝐱": 555,
    "ᴀɴᴏɴʏᴍᴏᴜꜱ ᴇᴍʙᴇʀ": 666,
    "МилфHunter": 500
}
TIMELY_REWARD = 1000
MARRIAGE_COST = 5000
MARRIAGE_ROLE_NAME = "💖 Брак"

intents = discord.Intents.all()
bot = commands.Bot(command_prefix="/", intents=intents)
tree = bot.tree

# ---------------- JSON Helpers ----------------
def load_json(file):
    if not os.path.exists(file):
        with open(file, "w", encoding="utf-8") as f:
            json.dump({}, f)
    with open(file, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(file, data):
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def ensure_user(user_id):
    data = load_json("economy.json")
    if str(user_id) not in data:
        data[str(user_id)] = {"balance": 0, "last_timely": None, "messages": 0, "voice_seconds": 0}
        save_json("economy.json", data)
    return data

# ---------------- Баннер ----------------
def create_profile_banner(user, balance, messages, voice_seconds):
    img = Image.open("banners/template.png").convert("RGBA")
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype("arial.ttf", 24)

    draw.text((50, 30), f"Ник: {user.display_name}", font=font, fill="white")
    draw.text((50, 70), f"Баланс: {balance} {CURRENCY}", font=font, fill="white")
    draw.text((50, 110), f"Сообщения: {messages}", font=font, fill="white")
    draw.text((50, 150), f"Голосовое время: {voice_seconds//60} мин", font=font, fill="white")

    with io.BytesIO() as image_binary:
        img.save(image_binary, "PNG")
        image_binary.seek(0)
        return discord.File(fp=image_binary, filename="banner.png")

# ---------------- Команды ----------------
@tree.command(name="balance", description="Проверить свой баланс")
async def balance(interaction: discord.Interaction):
    data = ensure_user(interaction.user.id)
    bal = data[str(interaction.user.id)]["balance"]
    await interaction.response.send_message(f"Ваш баланс: {bal} {CURRENCY}")

@tree.command(name="timely", description="Забрать награду каждые 12 часов")
async def timely(interaction: discord.Interaction):
    data = ensure_user(interaction.user.id)
    last = data[str(interaction.user.id)]["last_timely"]
    now = datetime.utcnow()
    if last:
        last_time = datetime.fromisoformat(last)
        if now - last_time < timedelta(hours=12):
            rem = timedelta(hours=12) - (now - last_time)
            await interaction.response.send_message(f"Награда уже забрана. Осталось: {rem}")
            return
    data[str(interaction.user.id)]["balance"] += TIMELY_REWARD
    data[str(interaction.user.id)]["last_timely"] = now.isoformat()
    save_json("economy.json", data)
    transactions = load_json("transactions.json")
    transactions.setdefault(str(interaction.user.id), []).append({"type": "timely", "amount": TIMELY_REWARD, "time": now.isoformat()})
    save_json("transactions.json", transactions)
    await interaction.response.send_message(f"Вы получили {TIMELY_REWARD} {CURRENCY}!")

@tree.command(name="shop", description="Магазин ролей")
async def shop(interaction: discord.Interaction):
    embed = discord.Embed(title="Магазин ролей", description="Выберите роль для покупки", color=0xDA70D6)
    for role, price in SHOP_ROLES.items():
        embed.add_field(name=role, value=f"Цена: {price} {CURRENCY}", inline=False)
    await interaction.response.send_message(embed=embed)

@tree.command(name="buy", description="Купить роль из магазина")
@app_commands.describe(role_name="Название роли")
async def buy(interaction: discord.Interaction, role_name: str):
    data = ensure_user(interaction.user.id)
    balance = data[str(interaction.user.id)]["balance"]
    if role_name not in SHOP_ROLES:
        await interaction.response.send_message("Роли нет в магазине!")
        return
    price = SHOP_ROLES[role_name]
    if balance < price:
        await interaction.response.send_message("Недостаточно средств!")
        return
    guild = interaction.guild
    role = discord.utils.get(guild.roles, name=role_name)
    if not role:
        role = await guild.create_role(name=role_name)
    await interaction.user.add_roles(role)
    data[str(interaction.user.id)]["balance"] -= price
    save_json("economy.json", data)
    transactions = load_json("transactions.json")
    transactions.setdefault(str(interaction.user.id), []).append({"type": "buy", "item": role_name, "amount": price, "time": datetime.utcnow().isoformat()})
    save_json("transactions.json", transactions)
    await interaction.response.send_message(f"Вы купили роль {role_name} за {price} {CURRENCY}!")

@tree.command(name="give", description="Передать валюту другому игроку")
@app_commands.describe(member="Кому передать", amount="Сколько передать")
async def give(interaction: discord.Interaction, member: discord.Member, amount: int):
    giver = ensure_user(interaction.user.id)
    receiver = ensure_user(member.id)
    if giver[str(interaction.user.id)]["balance"] < amount:
        await interaction.response.send_message("Недостаточно средств!")
        return
    giver[str(interaction.user.id)]["balance"] -= amount
    receiver[str(member.id)]["balance"] += amount
    save_json("economy.json", giver)
    save_json("economy.json", receiver)
    now = datetime.utcnow().isoformat()
    transactions = load_json("transactions.json")
    transactions.setdefault(str(interaction.user.id), []).append({"type":"give","to":member.id,"amount":amount,"time":now})
    transactions.setdefault(str(member.id), []).append({"type":"receive","from":interaction.user.id,"amount":amount,"time":now})
    save_json("transactions.json", transactions)
    await interaction.response.send_message(f"Вы передали {amount} {CURRENCY} пользователю {member.mention}")

@tree.command(name="profile", description="Посмотреть профиль")
async def profile(interaction: discord.Interaction):
    data = ensure_user(interaction.user.id)
    bal = data[str(interaction.user.id)]["balance"]
    messages = data[str(interaction.user.id)]["messages"]
    voice_seconds = data[str(interaction.user.id)]["voice_seconds"]

    file = create_profile_banner(interaction.user, bal, messages, voice_seconds)
    
    embed = discord.Embed(title=f"Профиль {interaction.user.display_name}", color=0xDA70D6)
    embed.set_image(url="attachment://banner.png")
    await interaction.response.send_message(file=file, embed=embed)

@tree.command(name="top_balance", description="Топ пользователей по балансу")
async def top_balance(interaction: discord.Interaction):
    data = load_json("economy.json")
    top = sorted(data.items(), key=lambda x: x[1]["balance"], reverse=True)[:10]
    desc = ""
    for i, (uid, info) in enumerate(top, 1):
        member = interaction.guild.get_member(int(uid))
        name = member.display_name if member else f"User {uid}"
        desc += f"{i}. {name} — {info['balance']} {CURRENCY}\n"
    embed = discord.Embed(title="Топ по балансу", description=desc, color=0xDA70D6)
    await interaction.response.send_message(embed=embed)

@tree.command(name="top_online", description="Топ пользователей по голосу")
async def top_online(interaction: discord.Interaction):
    data = load_json("economy.json")
    top = sorted(data.items(), key=lambda x: x[1]["voice_seconds"], reverse=True)[:10]
    desc = ""
    for i, (uid, info) in enumerate(top, 1):
        member = interaction.guild.get_member(int(uid))
        name = member.display_name if member else f"User {uid}"
        desc += f"{i}. {name} — {info['voice_seconds']//60} мин\n"
    embed = discord.Embed(title="Топ по онлайну", description=desc, color=0xDA70D6)
    await interaction.response.send_message(embed=embed)

# ---------------- Marry с кнопками ----------------
class MarryView(ui.View):
    def __init__(self, proposer: discord.Member, target: discord.Member):
        super().__init__(timeout=60)
        self.proposer = proposer
        self.target = target

    @ui.button(label="Да", style=discord.ButtonStyle.green)
    async def accept(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user != self.target:
            await interaction.response.send_message("Это не ваш брак!", ephemeral=True)
            return
        data = ensure_user(self.proposer.id)
        if data[str(self.proposer.id)]["balance"] < MARRIAGE_COST:
            await interaction.response.send_message("У вас недостаточно средств!", ephemeral=True)
            return
        data[str(self.proposer.id)]["balance"] -= MARRIAGE_COST
        save_json("economy.json", data)
        guild = interaction.guild
        role = discord.utils.get(guild.roles, name=MARRIAGE_ROLE_NAME)
        if not role:
            role = await guild.create_role(name=MARRIAGE_ROLE_NAME)
        await self.proposer.add_roles(role)
        await self.target.add_roles(role)
        marriages = load_json("marriages.json")
        marriages[str(self.proposer.id)] = self.target.id
        save_json("marriages.json", marriages)
        await interaction.response.edit_message(content=f"{self.proposer.mention} и {self.target.mention} теперь в браке! 💖", view=None)

    @ui.button(label="Нет", style=discord.ButtonStyle.red)
    async def decline(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user != self.target:
            await interaction.response.send_message("Это не ваш брак!", ephemeral=True)
            return
        await interaction.response.edit_message(content=f"{self.target.mention} отказался от брака.", view=None)

@tree.command(name="marry", description="Предложить брак")
@app_commands.describe(target="Кого хотите женить/выходить")
async def marry(interaction: discord.Interaction, target: discord.Member):
    if interaction.user.id == target.id:
        await interaction.response.send_message("Нельзя жениться на себе!")
        return
    view = MarryView(interaction.user, target)
    await interaction.response.send_message(f"{target.mention}, {interaction.user.mention} предлагает вам брак за {MARRIAGE_COST} {CURRENCY}!", view=view)

@tree.command(name="transactions", description="Посмотреть свои транзакции")
async def transactions(interaction: discord.Interaction):
    transactions = load_json("transactions.json")
    user_tx = transactions.get(str(interaction.user.id), [])
    if not user_tx:
        await interaction.response.send_message("У вас нет транзакций.")
        return
    desc = ""
    for tx in user_tx[-10:]:
        if tx["type"] == "timely":
            desc += f"+{tx['amount']} {CURRENCY} — Timely\n"
        elif tx["type"] == "buy":
            desc += f"-{tx['amount']} {CURRENCY} — Куплено {tx['item']}\n"
        elif tx["type"] == "give":
            desc += f"-{tx['amount']} {CURRENCY} → <@{tx['to']}>\n"
        elif tx["type"] == "receive":
            desc += f"+{tx['amount']} {CURRENCY} ← <@{tx['from']}>\n"
    embed = discord.Embed(title="Последние транзакции", description=desc, color=0xDA70D6)
    await interaction.response.send_message(embed=embed)

# ---------------- Сообщения и голос ----------------
@bot.event
async def on_message(message):
    if message.author.bot:
        return
    data = ensure_user(message.author.id)
    data[str(message.author.id)]["messages"] += 1
    save_json("economy.json", data)
    await bot.process_commands(message)

@bot.event
async def on_voice_state_update(member, before, after):
    if before.channel is None and after.channel is not None:
        member.join_time = datetime.utcnow()
    elif before.channel is not None and after.channel is None:
        if hasattr(member, "join_time"):
            delta = (datetime.utcnow() - member.join_time).total_seconds()
            data = ensure_user(member.id)
            data[str(member.id)]["voice_seconds"] += int(delta)
            save_json("economy.json", data)

# ---------------- Запуск ----------------
@bot.event
async def on_ready():
    print(f"Бот {bot.user} запущен!")
    try:
        synced = await tree.sync()
        print(f"Синхронизировано {len(synced)} команд")
    except Exception as e:
        print(e)

bot.run(TOKEN)
