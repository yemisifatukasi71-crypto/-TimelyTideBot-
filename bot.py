import os
import logging
import asyncio
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from database import Database
from reminders import ReminderManager

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Get token from environment variables
BOT_TOKEN = os.environ.get("TELEGRAM_TOKEN")
if not BOT_TOKEN:
    raise ValueError("No TELEGRAM_TOKEN found in environment variables")

# Initialize database and reminder manager
db = Database()
reminder_manager = ReminderManager(db)

# User session states
WAITING_FOR_REMINDER_TEXT = 1
WAITING_FOR_REMINDER_TIME = 2
WAITING_FOR_SCHEDULE_TASK = 3
WAITING_FOR_SCHEDULE_TIME = 4

# Time presets
TIME_PRESETS = {
    "5 minutes": 5,
    "15 minutes": 15,
    "30 minutes": 30,
    "1 hour": 60,
    "2 hours": 120,
    "4 hours": 240,
    "8 hours": 480,
    "12 hours": 720,
    "24 hours": 1440
}

# Tide emojis
TIDE_EMOJIS = {
    "high_tide": "🌊",
    "low_tide": "🏖️",
    "rising": "📈",
    "falling": "📉",
    "reminder": "⏰",
    "schedule": "📅",
    "task": "✅"
}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a welcome message when /start is issued."""
    user = update.effective_user
    await db.add_user(user.id, user.username or "Unknown", user.first_name)
    
    welcome_message = (
        f"🌊 **Welcome {user.first_name} to TimelyTide Bot!**\n\n"
        f"⚓ Your personal time management assistant. Stay on top of your tasks with the rhythm of the tide!\n\n"
        f"**🌊 Commands:**\n"
        f"⏰ `/remindme` - Set a reminder\n"
        f"📅 `/schedule` - Schedule a task\n"
        f"📋 `/mytasks` - View all your tasks\n"
        f"⏳ `/today` - View today's tasks\n"
        f"✅ `/complete` - Mark a task as complete\n"
        f"🗑️ `/delete` - Delete a task\n"
        f"📊 `/stats` - View your statistics\n"
        f"📢 `/reminders` - View your reminders\n"
        f"❓ `/help` - Show this message again\n\n"
        f"*Let the tide guide your time!* 🌊"
    )
    await update.message.reply_text(welcome_message, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a help message."""
    help_text = (
        "🌊 **TimelyTide Bot Help**\n\n"
        "**⏰ Reminders**\n"
        "/remindme - Set a reminder with custom time\n"
        "/reminders - View your active reminders\n\n"
        "**📅 Scheduling**\n"
        "/schedule - Schedule a task with due date\n"
        "/today - View tasks due today\n"
        "/mytasks - View all your tasks\n\n"
        "**✅ Task Management**\n"
        "/complete - Mark a task as complete\n"
        "/delete - Delete a task\n\n"
        "**📊 Statistics**\n"
        "/stats - View your productivity stats\n\n"
        "**💡 Tips**\n"
        "• Set reminders for important deadlines\n"
        "• Schedule tasks to stay organized\n"
        "• Track your completion rate\n"
        "• Use the tide theme to stay motivated!\n\n"
        "🚀 Let the tide carry you to success!"
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

async def remindme(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the process of setting a reminder."""
    context.user_data['state'] = WAITING_FOR_REMINDER_TEXT
    
    keyboard = [
        [InlineKeyboardButton("⏰ Custom Time", callback_data="reminder_custom")]
    ]
    
    # Add time preset buttons
    for i, (label, minutes) in enumerate(list(TIME_PRESETS.items())[:4]):
        if i % 2 == 0:
            row = []
        row.append(InlineKeyboardButton(f"{label}", callback_data=f"reminder_{minutes}"))
        if i % 2 == 1 or i == len(list(TIME_PRESETS.items())[:4]) - 1:
            keyboard.append(row)
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"{TIDE_EMOJIS['reminder']} **Set a Reminder**\n\n"
        f"Please enter your reminder text or choose a time preset:\n\n"
        f"*Example: 'Meeting at 3 PM' or 'Take medicine'*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def handle_reminder_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle reminder text input."""
    if context.user_data.get('state') != WAITING_FOR_REMINDER_TEXT:
        return
    
    reminder_text = update.message.text
    context.user_data['reminder_text'] = reminder_text
    context.user_data['state'] = WAITING_FOR_REMINDER_TIME
    
    keyboard = []
    for i, (label, minutes) in enumerate(list(TIME_PRESETS.items())):
        if i % 2 == 0:
            row = []
        row.append(InlineKeyboardButton(f"{label}", callback_data=f"reminder_{minutes}"))
        if i % 2 == 1 or i == len(TIME_PRESETS) - 1:
            keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("⏰ Custom Time", callback_data="reminder_custom")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"{TIDE_EMOJIS['reminder']} **Reminder:** {reminder_text}\n\n"
        f"When should I remind you? Choose a time:",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def handle_reminder_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle reminder time selection."""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    reminder_text = context.user_data.get('reminder_text', 'Reminder')
    
    if query.data == "reminder_custom":
        await query.edit_message_text(
            f"{TIDE_EMOJIS['reminder']} **Custom Time**\n\n"
            f"Please enter the time in minutes (e.g., '30' for 30 minutes):"
        )
        context.user_data['state'] = WAITING_FOR_REMINDER_TIME
        return
    
    # Extract minutes from callback data
    minutes = int(query.data.replace("reminder_", ""))
    reminder_time = datetime.now() + timedelta(minutes=minutes)
    
    # Save reminder to database
    try:
        reminder_id = db.add_reminder(user_id, reminder_text, reminder_time)
        
        # Schedule the reminder
        await reminder_manager.schedule_reminder(
            user_id, reminder_id, reminder_text, reminder_time
        )
        
        await query.edit_message_text(
            f"✅ **Reminder Set!**\n\n"
            f"📝 {reminder_text}\n"
            f"⏰ {reminder_time.strftime('%Y-%m-%d %H:%M')}\n"
            f"⏳ In {minutes} minutes\n\n"
            f"{TIDE_EMOJIS['reminder']} I'll remind you when the time comes!",
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Error saving reminder: {e}")
        await query.edit_message_text(
            "❌ Sorry, there was an error setting your reminder. Please try again."
        )
    
    context.user_data.clear()

async def schedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start the process of scheduling a task."""
    context.user_data['state'] = WAITING_FOR_SCHEDULE_TASK
    
    keyboard = [
        [InlineKeyboardButton("📅 Today", callback_data="schedule_today")],
        [InlineKeyboardButton("📅 Tomorrow", callback_data="schedule_tomorrow")],
        [InlineKeyboardButton("📅 Next 3 Days", callback_data="schedule_3days")],
        [InlineKeyboardButton("📅 Next Week", callback_data="schedule_week")],
        [InlineKeyboardButton("📅 Custom Date (YYYY-MM-DD)", callback_data="schedule_custom")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"{TIDE_EMOJIS['schedule']} **Schedule a Task**\n\n"
        f"Please enter your task description:\n\n"
        f"*Example: 'Complete project report' or 'Buy groceries'*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def handle_schedule_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle task description input."""
    if context.user_data.get('state') != WAITING_FOR_SCHEDULE_TASK:
        return
    
    task_description = update.message.text
    context.user_data['task_description'] = task_description
    
    keyboard = [
        [InlineKeyboardButton("📅 Today", callback_data="schedule_today")],
        [InlineKeyboardButton("📅 Tomorrow", callback_data="schedule_tomorrow")],
        [InlineKeyboardButton("📅 Next 3 Days", callback_data="schedule_3days")],
        [InlineKeyboardButton("📅 Next Week", callback_data="schedule_week")],
        [InlineKeyboardButton("📅 Custom Date (YYYY-MM-DD)", callback_data="schedule_custom")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        f"{TIDE_EMOJIS['task']} **Task:** {task_description}\n\n"
        f"When is this due? Choose a date:",
        reply_markup=reply_markup
    )

async def handle_schedule_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle schedule date selection."""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    task_description = context.user_data.get('task_description', 'Task')
    
    today = datetime.now().date()
    if query.data == "schedule_today":
        due_date = today
    elif query.data == "schedule_tomorrow":
        due_date = today + timedelta(days=1)
    elif query.data == "schedule_3days":
        due_date = today + timedelta(days=3)
    elif query.data == "schedule_week":
        due_date = today + timedelta(days=7)
    elif query.data == "schedule_custom":
        await query.edit_message_text(
            f"📝 **Custom Date**\n\n"
            f"Please enter the date (YYYY-MM-DD):\n"
            f"Example: 2026-07-15"
        )
        context.user_data['state'] = WAITING_FOR_SCHEDULE_TIME
        return
    else:
        due_date = today + timedelta(days=1)
    
    # Save task to database
    try:
        task_id = db.add_task(user_id, task_description, due_date.strftime("%Y-%m-%d"))
        
        await query.edit_message_text(
            f"✅ **Task Scheduled!**\n\n"
            f"📝 {task_description}\n"
            f"📅 Due: {due_date.strftime('%Y-%m-%d')}\n"
            f"🆔 ID: {task_id}\n\n"
            f"{TIDE_EMOJIS['task']} Stay productive! The tide is with you!",
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Error saving task: {e}")
        await query.edit_message_text(
            "❌ Sorry, there was an error scheduling your task. Please try again."
        )
    
    context.user_data.clear()

async def mytasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show all tasks for the user."""
    user_id = update.effective_user.id
    tasks = db.get_tasks(user_id)
    
    if not tasks:
        await update.message.reply_text(
            "🌊 No tasks found. Use /schedule to create one!"
        )
        return
    
    # Group tasks by status
    pending = [t for t in tasks if t['status'] == 'pending']
    completed = [t for t in tasks if t['status'] == 'completed']
    
    message = f"{TIDE_EMOJIS['high_tide']} **Your Tasks**\n\n"
    
    if pending:
        message += "**📋 Pending Tasks:**\n"
        for i, task in enumerate(pending, 1):
            due_date = task['due_date'] or "No due date"
            message += f"{i}. {TIDE_EMOJIS['task']} {task['description']}\n"
            message += f"   📅 Due: {due_date}\n"
            message += f"   🆔 ID: `{task['id']}`\n\n"
    else:
        message += "✅ No pending tasks! Great job! 🎉\n\n"
    
    if completed:
        message += "**✅ Completed Tasks:**\n"
        for i, task in enumerate(completed[:5], 1):
            message += f"{i}. ~~{task['description']}~~ ✅\n"
        if len(completed) > 5:
            message += f"... and {len(completed)-5} more completed tasks\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show today's tasks."""
    user_id = update.effective_user.id
    today_date = datetime.now().strftime("%Y-%m-%d")
    tasks = db.get_tasks_by_date(user_id, today_date)
    
    if not tasks:
        await update.message.reply_text(
            f"{TIDE_EMOJIS['low_tide']} No tasks due today! Enjoy the calm tide! 🌊"
        )
        return
    
    message = f"📅 **Tasks Due Today** ({today_date})\n\n"
    for i, task in enumerate(tasks, 1):
        status = "✅" if task['status'] == 'completed' else "⏳"
        message += f"{i}. {status} {TIDE_EMOJIS['task']} {task['description']}\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def reminders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show active reminders."""
    user_id = update.effective_user.id
    reminders = db.get_active_reminders(user_id)
    
    if not reminders:
        await update.message.reply_text(
            f"{TIDE_EMOJIS['reminder']} No active reminders set."
        )
        return
    
    message = f"{TIDE_EMOJIS['high_tide']} **Your Active Reminders**\n\n"
    for i, reminder in enumerate(reminders, 1):
        reminder_time = datetime.fromisoformat(reminder['reminder_time'])
        time_left = reminder_time - datetime.now()
        hours = time_left.seconds // 3600
        minutes = (time_left.seconds % 3600) // 60
        
        if time_left.days > 0:
            time_str = f"{time_left.days}d {hours}h"
        elif hours > 0:
            time_str = f"{hours}h {minutes}m"
        else:
            time_str = f"{minutes}m"
        
        message += f"{i}. {TIDE_EMOJIS['reminder']} {reminder['text']}\n"
        message += f"   ⏰ {reminder_time.strftime('%Y-%m-%d %H:%M')} ({time_str} left)\n"
        message += f"   🆔 ID: `{reminder['id']}`\n\n"
    
    message += "\n*Note: Reminders will auto-delete after triggering*"
    await update.message.reply_text(message, parse_mode='Markdown')

async def complete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mark a task as complete."""
    user_id = update.effective_user.id
    args = context.args
    
    if not args:
        tasks = db.get_tasks(user_id, status='pending')
        if not tasks:
            await update.message.reply_text("✅ No pending tasks to complete!")
            return
        
        message = "✅ **Mark a task as complete**\n\n"
        message += "Use: /complete [task_id]\n\n"
        message += "Your pending tasks:\n"
        for task in tasks:
            message += f"🆔 `{task['id']}` - {task['description']}\n"
        
        await update.message.reply_text(message, parse_mode='Markdown')
        return
    
    try:
        task_id = int(args[0])
        if db.complete_task(task_id, user_id):
            await update.message.reply_text(
                f"✅ Task #{task_id} completed! {TIDE_EMOJIS['high_tide']} Great job!"
            )
        else:
            await update.message.reply_text("❌ Task not found or already completed.")
    except ValueError:
        await update.message.reply_text("❌ Please provide a valid task ID. Example: /complete 5")

async def delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Delete a task."""
    user_id = update.effective_user.id
    args = context.args
    
    if not args:
        tasks = db.get_tasks(user_id)
        if not tasks:
            await update.message.reply_text("📭 No tasks to delete.")
            return
        
        message = "🗑️ **Delete a task**\n\n"
        message += "Use: /delete [task_id]\n\n"
        message += "Your tasks:\n"
        for task in tasks[:10]:
            status = "✅" if task['status'] == 'completed' else "⏳"
            message += f"🆔 `{task['id']}` - {status} {task['description']}\n"
        
        await update.message.reply_text(message, parse_mode='Markdown')
        return
    
    try:
        task_id = int(args[0])
        if db.delete_task(task_id, user_id):
            await update.message.reply_text(f"🗑️ Task #{task_id} has been deleted.")
        else:
            await update.message.reply_text("❌ Task not found.")
    except ValueError:
        await update.message.reply_text("❌ Please provide a valid task ID. Example: /delete 5")

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show task statistics."""
    user_id = update.effective_user.id
    stats_data = db.get_stats(user_id)
    
    if stats_data['total'] == 0:
        await update.message.reply_text(
            f"{TIDE_EMOJIS['low_tide']} No tasks yet. Start scheduling with /schedule!"
        )
        return
    
    completion_rate = (stats_data['completed'] / stats_data['total'] * 100) if stats_data['total'] > 0 else 0
    
    # Determine tide message
    if completion_rate >= 80:
        tide_message = f"{TIDE_EMOJIS['high_tide']} High tide of productivity! Amazing work!"
    elif completion_rate >= 50:
        tide_message = f"{TIDE_EMOJIS['rising']} The tide is rising! Keep going!"
    elif completion_rate >= 20:
        tide_message = f"{TIDE_EMOJIS['falling']} The tide is falling. Let's pick it up!"
    else:
        tide_message = f"{TIDE_EMOJIS['low_tide']} Low tide. Time to start fresh!"
    
    message = f"🌊 **Your Productivity Tide**\n\n"
    message += f"📝 Total Tasks: {stats_data['total']}\n"
    message += f"⏳ Pending: {stats_data['pending']}\n"
    message += f"✅ Completed: {stats_data['completed']}\n"
    message += f"📈 Completion Rate: {completion_rate:.1f}%\n\n"
    message += f"{tide_message}\n\n"
    
    message += "**Tasks by Category:**\n"
    for category, count in stats_data['by_category'].items():
        message += f"📌 {category}: {count}\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle unknown commands."""
    await update.message.reply_text(
        "❓ Unknown command. Use /help to see available commands."
    )

def main():
    """Start the bot."""
    # Create the Application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("remindme", remindme))
    application.add_handler(CommandHandler("reminders", reminders))
    application.add_handler(CommandHandler("schedule", schedule))
    application.add_handler(CommandHandler("mytasks", mytasks))
    application.add_handler(CommandHandler("today", today))
    application.add_handler(CommandHandler("complete", complete))
    application.add_handler(CommandHandler("delete", delete))
    application.add_handler(CommandHandler("stats", stats))
    
    # Message handlers
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, 
        handle_reminder_text
    ))
    
    # Callback handlers
    application.add_handler(CallbackQueryHandler(handle_reminder_time, pattern="^reminder_"))
    application.add_handler(CallbackQueryHandler(handle_schedule_date, pattern="^schedule_"))
    
    # Unknown command handler
    application.add_handler(MessageHandler(filters.COMMAND, unknown))
    
    # Start the bot
    print(f"🌊 TimelyTideBot is running! {TIDE_EMOJIS['high_tide']}")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
