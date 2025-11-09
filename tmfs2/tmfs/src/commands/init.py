class CommandError(Exception):
    """Base exception for command errors"""
    pass

class FileNotFoundError(CommandError):
    """File not found error"""
    def __init__(self, filename):
        super().__init__(f"File not found: {filename}")

async def execute_command(command, **kwargs):
    """Execute CLI commands"""
    # Remove command from kwargs as it's not needed by the functions
    kwargs.pop('command', None)
    
    if command == "list":
        from .list import list_versions
        await list_versions(**kwargs)
    elif command == "restore":
        from .restore import restore_version
        await restore_version(**kwargs)
    elif command == "info":
        from .info import show_info
        await show_info(**kwargs)
    elif command == "cleanup":
        from .cleanup import cleanup_versions
        await cleanup_versions(**kwargs)
    elif command == "diff":
        from .diff import show_diff
        await show_diff(**kwargs)