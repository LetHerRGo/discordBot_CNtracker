import discord
from discord.ext import tasks, commands
import requests
import sqlite3
from datetime import datetime
import re
from dotenv import load_dotenv
import os

#Get CN token
def get_token():
    api_key = os.getenv("CN_APIKEY")
    api_secret = os.getenv("CN_SECRET")
    endpoint_url = os.getenv("CN_GEN_TOKEN_URL")  
    params = {
    'grant_type': 'client_credentials'}
    headers = {
    'Content-Type': 'application/x-www-form-urlencoded',
    'x-apikey': api_key}
    response = requests.post(endpoint_url, headers=headers, auth=(api_key, api_secret), params=params)
    if response.status_code == 200:
        data = response.json()
        token = data.get('access_token')
        tracking_headers = {
                'Authorization': 'Bearer ' + token,
                'Content-Type': 'application/json',}
        return tracking_headers
    else:
        print(f"Failed to fetch data. Status code: {response.status_code}")
        return response.status_code


# Define tracking function
def tracking_function(ctnr_number):

    tracking_params = {
        'equipmentIds': ctnr_number
    }

    tracking_url = os.getenv("CN_TRACKING_URL")
    tracking_headers = get_token()
    tracking_request = requests.get(tracking_url, headers=tracking_headers, params=tracking_params)

    if tracking_request.status_code == 200:
        shipment_info = tracking_request.json()
        

        EquiptmentID = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["EquipmentId"]
        ETA_Station = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["ETA"]["Location"]["Station"]
        ETA_ProvState = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["ETA"]["Location"]["ProvState"]
        ETA_time = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["ETA"]["Time"]
        ETA_Description = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["ETA"]["Description"]

        LAST_Station = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["Event"]["Location"]["Station"]
        LAST_ProvState = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["Event"]["Location"]["ProvState"]
        LAST_time = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["Event"]["Time"]
        LAST_Description = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["Event"]["Description"]
        LFD = shipment_info["ThirdPartyIntermodalShipment"]["Equipment"][0]["StorageCharge"]["LastFreeDay"]

        message_content = (
            f'Container#: {EquiptmentID}   ETA: {ETA_time}   LFD: {LFD} \n'
            f'ETA: {ETA_Station}, {ETA_ProvState}, {ETA_time}, {ETA_Description}\n'
            f'LastReport: {LAST_Station}, {LAST_ProvState}, {LAST_time}, {LAST_Description}\n'
        )
        return EquiptmentID, ETA_Station, ETA_ProvState, ETA_time, ETA_Description, LAST_Station, LAST_ProvState, LAST_time, LAST_Description, LFD, message_content

    else:
        print(f'Status code: {tracking_request.status_code}')
        return tracking_request.status_code


# Define the intents your bot requires
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents)

@bot.event
async def on_ready():
    print('Logged in as {0.user}'.format(bot))
    my_task.start()

#tracking command
@bot.command()
async def track(ctx, received_ctnr_number):
    ctnr_number = received_ctnr_number[:10].strip()
    print(ctnr_number)
    message_content = tracking_function(ctnr_number)
    message = await ctx.channel.send(message_content[10])
    await message.add_reaction('✅')
    await message.add_reaction('❌')





@bot.command()
async def all(ctx, table_name):

    conn = sqlite3.connect('D:\discordbot\cn_containers.db')
    cursor = conn.cursor()
    cursor.execute(f"SELECT * FROM {table_name}")
    data_intable = cursor.fetchall()

    for item in data_intable:
        ctnr_number_intable = item[1]
        client_name_intable = item[2]
        message_content = tracking_function(ctnr_number_intable)
        message = await ctx.channel.send(f"**```yaml\n{client_name_intable}```**{message_content[10]}")
        await message.add_reaction('✅')
        await message.add_reaction('❌')

@bot.event
async def on_reaction_add(reaction, user):
    dc_channel_num = os.getenv("DC_CHANNEL_NUM")
    if user.bot:  # Ignore reactions by bots
        return

    if str(reaction.emoji) == '❌':
        # Remove the ctnr_number from the SQLite table
        ctnr_number_to_remove = get_ctnr_number_from_message(reaction.message)
        remove_ctnr_number_from_database(ctnr_number_to_remove)
        print(f'{ctnr_number_to_remove} has been removed.')
        channel = bot.get_channel(dc_channel_num)
        await channel.send(f'{ctnr_number_to_remove} has been removed.')

def get_ctnr_number_from_message(reaction_message):
    # Use regular expression to find the container number
    message_content = reaction_message.content
    match = re.search(r'Container#: (\S+)', message_content)
    if match:
        ctnr_number = match.group(1)
        return ctnr_number
    else:
        return None

def remove_ctnr_number_from_database(ctnr_number):
    # Remove the ctnr_number from the SQLite table
    conn = sqlite3.connect('D:\discordbot\cn_containers.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM helios WHERE ctnr_number = ?", (ctnr_number,))
    conn.commit()
    conn.close()
    
    

        
#add ctnr and client into table
@bot.command()
async def add(ctx, received_ctnr_number, received_client_name):

    add_ctnr_number = received_ctnr_number[:10].strip()
    add_client_name = received_client_name.strip()
    conn = sqlite3.connect('D:\discordbot\cn_containers.db')
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT * FROM helios WHERE ctnr_number = ?", (add_ctnr_number,))
        check_row = cursor.fetchone()
        conn.commit()

        if check_row is not None:
            await ctx.channel.send(f'{received_ctnr_number} is in table already, please check and re-enter!')
            return

    except sqlite3.Error as e:
        print(f'Error inserting/retrieving data: {e}')
        return
    
    try:
        insert_data = (add_ctnr_number, add_client_name)
        insert_sql = """
        INSERT INTO helios (ctnr_number, client_name, ETA, LAST_Description) VALUES (?, ?, NULL, NULL)
        """
        cursor.execute(insert_sql, insert_data)
        cursor.execute("SELECT * FROM helios WHERE ctnr_number = ?", (add_ctnr_number,))
        check_row = cursor.fetchone()
        conn.commit()

        if check_row is not None:
            await ctx.channel.send(f'{add_client_name}\'s shipment {received_ctnr_number} has been added!')
            print(f'{received_ctnr_number} is added')

    except sqlite3.Error as e:
        print(f'Error inserting/retrieving data: {e}')

    finally:
        conn.close()


#periodically send update
@tasks.loop(minutes=5.0)  # Run the task every 10 mins
async def my_task():
    dc_channel_num = os.getenv("DC_CHANNEL_NUM")
    print('running')

    conn = sqlite3.connect('D:\discordbot\cn_containers.db')
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM helios")
    data_intable = cursor.fetchall()
    channel = bot.get_channel(dc_channel_num)
    current_time = datetime.now()
    print("time: ", current_time)

    for item in data_intable:

        ctnr_number_intable = item[1]
        client_name_intable = item[2]
        ETA_intable = item[3]
        LAST_Description_intable = item[4] 
        message_content = tracking_function(ctnr_number_intable)
        ETA = message_content[3]
        LFD = message_content[9]
        LAST_Description = message_content[8]
            


        if LAST_Description != LAST_Description_intable and LAST_Description == 'AT DESTINATION':
            await channel.send(f"**```yaml\n{client_name_intable}'s shipment was just ARRIVED at terminal!🏚️```**{message_content[10]}")
            cursor.execute("UPDATE helios SET LAST_Description = ? WHERE CTNR_NUMBER = ?", (LAST_Description, ctnr_number_intable))
            conn.commit()
        elif LAST_Description != LAST_Description_intable and LAST_Description == 'NOTIFIED':
            await channel.send(f"**```yaml\n{client_name_intable}'s shipment has been GROUNDED please pick up ASAP!⏳```**{message_content[10]}")
            cursor.execute("UPDATE helios SET LAST_Description = ? WHERE CTNR_NUMBER = ?", (LAST_Description, ctnr_number_intable))
            conn.commit()
        elif LAST_Description != LAST_Description_intable and LAST_Description == 'OUT-GATE':
            message = await channel.send(f"**```yaml\n{client_name_intable}'s shipment has been PICKED UP! React ❌ to remove container from list.```**{message_content[10]}")
            await message.add_reaction('❌')
            cursor.execute("UPDATE helios SET LAST_Description = ? WHERE CTNR_NUMBER = ?", (LAST_Description, ctnr_number_intable))
            conn.commit()
        else:
            pass



        #Compare the ETAs
        if ETA_intable and ETA and ETA_intable != ETA:            
            ETA_comparable = datetime.strptime(ETA.rsplit(' ', 1)[0], '%Y-%m-%d %H:%M')
            ETA_intable_comparable = datetime.strptime(ETA_intable.rsplit(' ', 1)[0], '%Y-%m-%d %H:%M')

            if ETA_comparable < ETA_intable_comparable:
                cursor.execute("UPDATE helios SET ETA = ? WHERE ctnr_number = ?", (ETA, ctnr_number_intable))
                conn.commit()
                await channel.send(f"**```yaml\n{client_name_intable}'s shipment has been PUSHED FORWARD from {ETA_intable} to {ETA}```**{message_content[10]}")

            elif ETA_comparable > ETA_intable_comparable:
                cursor.execute("UPDATE helios SET ETA = ? WHERE ctnr_number = ?", (ETA, ctnr_number_intable))
                conn.commit()
                await channel.send(f"**```yaml\n{client_name_intable}'s shipment has been DELAYED from {ETA_intable} to {ETA}```**{message_content[10]}")

            else:
                pass
        elif ETA is not None and ETA_intable is None:
            await channel.send(f"**```yaml\n{client_name_intable}'s shipment was just RAMPED please check ETA!🕘```**{message_content[10]}")
            cursor.execute("UPDATE helios SET ETA = ? WHERE ctnr_number = ?", (ETA, ctnr_number_intable))
            conn.commit()

        else: 
            #print(message_content[3])
            #await channel.send(f"**```yaml\n{client_name_intable}```**{message_content[10]}")
            #await channel.send('ETA not available')
            pass


#bot token
dc_bot_token = os.getenv("DC_BOT_TOKEN")
bot.run(dc_bot_token)

