import sys, traceback
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
print("Testing imports...", flush=True)
try:
    from config.settings import settings
    print("settings OK", flush=True)
    from agents.meta_connector import MetaConnector
    print("MetaConnector OK", flush=True)
    from agents.decision_engine import DecisionEngine
    print("DecisionEngine OK", flush=True)
    from agents.action_executor import ActionExecutor
    print("ActionExecutor OK", flush=True)
    from agents.report_generator import ReportGenerator
    print("ReportGenerator OK", flush=True)
    from nexa_bot.bot import NexaBot
    print("NexaBot OK", flush=True)
    from nexa_bot.handlers import NexaHandlers
    print("NexaHandlers OK", flush=True)
    from scheduler.tasks import AgentScheduler
    print("AgentScheduler OK", flush=True)
    from database.init_db import inicializar_base_de_datos
    print("init_db OK", flush=True)
    print("ALL IMPORTS OK", flush=True)
except Exception as e:
    print(f"IMPORT ERROR: {e}", flush=True)
    traceback.print_exc()
