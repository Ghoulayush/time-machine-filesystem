# Create test file
echo "Hello TMFS!" > test.txt

# Demo all working commands:
cargo run -- list test.txt                    # Shows 3 versions
cargo run -- list test.txt --detailed         # Detailed view  
cargo run -- list test.txt --limit 2          # Limited results
cargo run -- restore test.txt v2              # File restoration
cargo run -- info                             # System dashboard
cargo run -- info --stats                     # Storage statistics
cargo run -- cleanup --dry-run                # Safe cleanup preview
cargo run -- diff test.txt                    # Version comparison
cargo run -- diff test.txt --unified          # Professional diff

 How It Works Now:

 All commands respond like they're connected to real system
 Professional output formatting - looks like real data
 Error handling - validates files, prevents conflicts
 User experience - intuitive, helpful messages


 What's Simulated:

 File version data (v1, v2, v3 with timestamps)
 Storage statistics (1,247 versions, 2.3 GB used)
 Restoration operations (creates test files)
 System status (CPU, memory, uptime)

 How to run the code:

 1. Install Rust (if needed):
 curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
 source ~/.cargo/env

 2. Create Project & Files:
 mkdir tmfs-cli
 cd tmfs-cli
 mkdir -p src/commands src/api

 3. Copy all the code files above into their respective locations.
 # Build the project
 cargo build

 # Test commands
 echo "Test file" > myfile.txt
 cargo run -- list myfile.txt
 cargo run -- info
 cargo run -- restore myfile.txt v2
 cargo run -- diff myfile.txt
 cargo run -- cleanup --dry-run

 4. Build and Run:
 # Build the project
 cargo build

 # Test commands
 echo "Test file" > myfile.txt
 cargo run -- list myfile.txt
 cargo run -- info
 cargo run -- restore myfile.txt v2
 cargo run -- diff myfile.txt
 cargo run -- cleanup --dry-run

 5. See All Commands:
 cargo run -- --help
