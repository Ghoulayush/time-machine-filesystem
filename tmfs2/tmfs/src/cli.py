import argparse
from pathlib import Path
import asyncio

def main():
    parser = argparse.ArgumentParser(description="Time Machine File System CLI")
    parser.add_argument('--version', action='version', version='0.1.0')
    
    subparsers = parser.add_subparsers(dest='command', help='Commands')
    
    # list command
    list_parser = subparsers.add_parser('list', help='List versions of a file')
    list_parser.add_argument('path', type=Path)
    list_parser.add_argument('--detailed', action='store_true', help='Show detailed information')
    list_parser.add_argument('--limit', '-n', type=int, help='Limit number of versions shown')
    
    # restore command
    restore_parser = subparsers.add_parser('restore', help='Restore a file version')
    restore_parser.add_argument('path', type=Path)
    restore_parser.add_argument('--version-id', help='Specific version to restore')
    restore_parser.add_argument('--timestamp', '-t', help='Timestamp to restore')
    restore_parser.add_argument('--latest', '-l', action='store_true', help='Restore latest version')
    restore_parser.add_argument('--output', '-o', type=Path, help='Output path')
    restore_parser.add_argument('--force', '-f', action='store_true', help='Overwrite existing files')
    
    # info command
    info_parser = subparsers.add_parser('info', help='Show system information')
    info_parser.add_argument('--stats', action='store_true', help='Show storage statistics')
    info_parser.add_argument('--status', action='store_true', help='Show system status')
    
    # cleanup command
    cleanup_parser = subparsers.add_parser('cleanup', help='Clean up old versions')
    cleanup_parser.add_argument('--older-than', type=int, help='Clean versions older than N days')
    cleanup_parser.add_argument('--keep-last', type=int, help='Keep only last N versions')
    cleanup_parser.add_argument('--dry-run', action='store_true', help='Preview cleanup without executing')
    cleanup_parser.add_argument('path', type=Path, nargs='?', help='File path')
    
    # diff command
    diff_parser = subparsers.add_parser('diff', help='Compare file versions')
    diff_parser.add_argument('path', type=Path)
    diff_parser.add_argument('--version-a', help='First version to compare')
    diff_parser.add_argument('--version-b', help='Second version to compare')
    diff_parser.add_argument('--unified', '-u', action='store_true', help='Use unified diff format')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Execute the appropriate command
    from commands import execute_command
    
    # Convert args to kwargs
    kwargs = vars(args)
    command = kwargs.pop('command')
    
    asyncio.run(execute_command(command, **kwargs))

if __name__ == '__main__':
    main()