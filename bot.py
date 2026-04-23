import os
import time
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv

import database as db
import sheets

# Load environment variables
load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

# Define Intents
intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user.name} ({bot.user.id})")
    db.init_db()

    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s)")
    except Exception as e:
        print(f"Failed to sync commands: {e}")

    poll_sheets.start()
    print("Started background polling for sheets.")


@bot.tree.command(
    name="link", description="Links a Google Sheet to the current channel."
)
@discord.app_commands.describe(url="The Google Sheet URL or ID")
async def link_sheet(interaction: discord.Interaction, url: str):
    """Links a Google Sheet to the current channel."""
    await interaction.response.defer()

    sheet_id = sheets.extract_sheet_id(url)

    # Verify access
    if not sheets.verify_sheet_access(sheet_id):
        await interaction.followup.send(
            f"Error: Cannot access sheet `{sheet_id}`. Make sure it is shared with the service account email."
        )
        return

    db.set_channel_link(interaction.channel_id, sheet_id)
    await interaction.followup.send(
        f"Successfully linked this channel to sheet ID `{sheet_id}`."
    )


@bot.tree.command(
    name="unlink", description="Unlinks the current channel from its Google Sheet."
)
async def unlink_sheet(interaction: discord.Interaction):
    """Unlinks the current channel from its Google Sheet."""
    existing = db.get_channel_link(interaction.channel_id)
    if existing:
        db.delete_channel_link(interaction.channel_id)
        await interaction.response.send_message(
            "Unlinked the spreadsheet from this channel."
        )
    else:
        await interaction.response.send_message(
            "This channel is not linked to any spreadsheet."
        )


class AnswerModal(discord.ui.Modal):
    def __init__(
        self,
        sheet_id: str,
        row_number: int,
        original_message_id: int,
        question_text: str,
        action: str = "submit",
    ):
        super().__init__(title="Answer Question")
        self.sheet_id = sheet_id
        self.row_number = row_number
        self.original_message_id = original_message_id
        self.question_text = question_text
        self.action = action  # 'submit', 'append', 'overwrite'

        self.answer_input = discord.ui.TextInput(
            label="Your Answer",
            style=discord.TextStyle.paragraph,
            placeholder="Type your answer here...",
            required=True,
        )
        self.add_item(self.answer_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        new_answer = self.answer_input.value

        if self.action == "append":
            current = sheets.get_answer(self.sheet_id, self.row_number)
            if current:
                new_answer = f"{current}\n---\n{new_answer}"

        success = sheets.write_answer(self.sheet_id, self.row_number, new_answer)
        if success:
            db.mark_question_answered(self.original_message_id, interaction.user.id)
            status = (
                "submitted"
                if self.action == "submit"
                else ("updated" if self.action == "append" else "overwritten")
            )
            
            if interaction.message:
                current_timestamp = int(time.time())
                base_content = interaction.message.content.split("\n\n*Status:*")[0]
                new_content = f"{base_content}\n\n*Status:* Answer {status} by {interaction.user.mention} <t:{current_timestamp}:R>"
                try:
                    await interaction.message.edit(content=new_content)
                except discord.DiscordException:
                    pass

            await interaction.followup.send(
                f"Response **{status}** successfully!", ephemeral=True
            )

            # Send DM to server owner with username and channel name
            if interaction.guild and interaction.guild.owner_id:
                try:
                    owner = await interaction.client.fetch_user(
                        interaction.guild.owner_id
                    )
                    
                    quote_text = "\n> ".join(self.question_text.split("\n"))
                    
                    dm_msg = (
                        f"**{interaction.user.name}** has **{status}** an answer in **#{interaction.channel.name}**.\n\n"
                        f"**Question:**\n> {quote_text}\n\n"
                        f"**Answer:**\n{new_answer}"
                    )
                    await owner.send(dm_msg)
                except discord.DiscordException:
                    pass
        else:
            await interaction.followup.send(
                "Failed to update Google Sheets. Please check logs.", ephemeral=True
            )


class UpdateOptionsView(discord.ui.View):
    def __init__(self, sheet_id: str, row_number: int, original_message_id: int, question_text: str):
        super().__init__(timeout=None)
        self.sheet_id = sheet_id
        self.row_number = row_number
        self.original_message_id = original_message_id
        self.question_text = question_text

    @discord.ui.button(
        label="Append to Answer", style=discord.ButtonStyle.primary, emoji="➕"
    )
    async def append_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await interaction.response.send_modal(
            AnswerModal(
                self.sheet_id, self.row_number, self.original_message_id, self.question_text, "append"
            )
        )

    @discord.ui.button(label="Overwrite", style=discord.ButtonStyle.danger, emoji="📝")
    async def overwrite_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        await interaction.response.send_modal(
            AnswerModal(
                self.sheet_id, self.row_number, self.original_message_id, self.question_text, "overwrite"
            )
        )


class AnswerQuestionView(discord.ui.View):
    def __init__(self, sheet_id: str, row_number: int):
        super().__init__(timeout=None)
        self.sheet_id = sheet_id
        self.row_number = row_number

    @discord.ui.button(label="Answer Question", style=discord.ButtonStyle.success)
    async def answer_btn(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        tracked_info = db.get_tracked_question(interaction.message.id)
        if tracked_info:
            channel_id, sheet_id, row_number, answered, author_id, question_text = tracked_info
            
            # fallback string
            if not question_text:
                question_text = "Unknown Question"
                
            if answered:
                # Permission check
                if (
                    interaction.user.id != author_id
                    and not interaction.user.guild_permissions.administrator
                ):
                    await interaction.response.send_message(
                        "Only the original answerer or an administrator can update this answer.",
                        ephemeral=True,
                    )
                    return
                await interaction.response.send_message(
                    "This question was already answered. What would you like to do?",
                    view=UpdateOptionsView(
                        self.sheet_id, self.row_number, interaction.message.id, question_text
                    ),
                    ephemeral=True,
                )
            else:
                await interaction.response.send_modal(
                    AnswerModal(
                        self.sheet_id, self.row_number, interaction.message.id, question_text, "submit"
                    )
                )
        else:
            await interaction.response.send_message(
                "Could not find this question in the tracking database.", ephemeral=True
            )


def format_character_name(channel_name: str) -> str:
    # Extract base name by stripping "-journal"
    if channel_name.endswith("-journal"):
        base_name = channel_name[:-8]
    elif channel_name.endswith("_journal"):  # Just in case
        base_name = channel_name[:-8]
    else:
        base_name = channel_name

    # Hardcoded map
    name_map = {
        "mar": "Mar",
        "sue-ann": "Sue Ann",
        "tess": "Tess",
        "cal": '"Cal"',
        "elara": "Elara",
        "pseel": "P'Seel",
    }

    if base_name in name_map:
        return name_map[base_name]

    # Default capitalization handling
    return base_name.replace("-", " ").replace("_", " ").title()


@tasks.loop(seconds=15)
async def poll_sheets():
    """Background task to poll all linked sheets for new questions."""
    # Group channels by sheet_id to perform sheet API calls fewer times
    sheets_linked = db.get_all_linked_sheets()
    for sheet_id in sheets_linked:
        channels_for_sheet = db.get_channels_for_sheet(sheet_id)
        if not channels_for_sheet:
            continue

        unanswered = sheets.get_unanswered_questions(sheet_id)

        for row_number, question in unanswered:
            for channel_id in channels_for_sheet:
                # Check if we already sent this question to this channel
                if not db.is_question_tracked(
                    channel_id, sheet_id, row_number, question
                ):
                    # We need to send it
                    channel = bot.get_channel(channel_id)
                    if channel:
                        try:
                            character_name = format_character_name(channel.name)
                            msg = await channel.send(
                                f"**Answer the following question about/as {character_name} as best you can:**\n{question}",
                                view=AnswerQuestionView(sheet_id, row_number),
                            )
                            # Record in database
                            db.add_tracked_question(
                                msg.id, channel_id, sheet_id, row_number, question
                            )
                        except discord.DiscordException as e:
                            print(
                                f"Failed to send message to channel {channel_id}: {e}"
                            )


@poll_sheets.before_loop
async def before_poll():
    await bot.wait_until_ready()


@bot.event
async def on_message(message):
    # Ignore our own messages
    if message.author == bot.user:
        return

    # Process other commands
    await bot.process_commands(message)


if __name__ == "__main__":
    if not TOKEN:
        print("Error: DISCORD_TOKEN not found in environment.")
    else:
        bot.run(TOKEN)
