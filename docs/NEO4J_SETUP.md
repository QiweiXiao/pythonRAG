# Neo4j Setup Guide

This guide explains how to set up Neo4j for PythonRAG's MCP server.

## Why Neo4j?

The MCP server requires Neo4j for persistent graph storage. Most CLI commands (analyze, search, quality, etc.) work without Neo4j.

## Quick Start

```bash
# Using Docker (recommended)
docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest

# Initialize connection
pythonrag init --uri bolt://localhost:7687 --user neo4j
# Enter password: password123

# Verify
pythonrag status
```

## Installation Options

### Option 1: Docker (Recommended)

#### Windows - Docker Desktop (Easiest)

1. **Install Docker Desktop**
   - Download: https://www.docker.com/products/docker-desktop/
   - Run the installer and follow the prompts
   - Ensure WSL2 is enabled (run in PowerShell as Administrator):
     ```powershell
     wsl --install
     ```
   - Restart your computer
   - Start Docker Desktop and wait for it to fully initialize

2. **Run Neo4j**
   ```powershell
   docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest
   ```

#### Windows - WSL2 Docker Engine (Lightweight)

If you prefer a lightweight setup without Docker Desktop:

1. **Enable WSL2** (run in PowerShell as Administrator):
   ```powershell
   wsl --install
   ```
   Restart your computer if prompted.

2. **Install Docker Engine in WSL2**:
   ```bash
   # Enter WSL
   wsl

   # Install Docker
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh

   # Add user to docker group (optional, avoids sudo)
   sudo usermod -aG docker $USER
   ```

3. **Start Docker and Run Neo4j**:
   ```bash
   # Start Docker service (needed after each WSL restart)
   sudo service docker start

   # Run Neo4j
   docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest
   ```

#### Linux

1. **Install Docker**
   ```bash
   # Ubuntu/Debian
   sudo apt update
   sudo apt install docker.io
   sudo systemctl start docker
   sudo systemctl enable docker
   ```

2. **Run Neo4j**
   ```bash
   docker run -d -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password123 neo4j:latest
   ```

### Option 2: Neo4j Desktop (Windows/macOS)

1. Download: https://neo4j.com/download-center/
2. Install and launch Neo4j Desktop
3. Create a new project
4. Add a local database (set password to `password123`)
5. Start the database

### Option 3: Neo4j Community Server (Linux)

```bash
# Download and extract
wget https://dist.neo4j.org/neo4j-community-5.x.x-unix.tar.gz
tar -xzf neo4j-community-5.x.x-unix.tar.gz
cd neo4j-community-5.x.x

# Configure (optional)
# Edit conf/neo4j.conf to set dbms.security.auth_enabled=true

# Start
./bin/neo4j console
```

## Port Explanation

Neo4j uses two ports:

| Port | Protocol | Purpose |
|------|----------|---------|
| **7474** | HTTP | Web browser interface (http://localhost:7474) |
| **7687** | Bolt | Application connections (bolt://localhost:7687) |

PythonRAG uses Bolt (7687) for database operations.

## Initialize Connection

After starting Neo4j, initialize the connection:

```bash
# Initialize database
pythonrag init --uri bolt://localhost:7687 --user neo4j
# Enter password when prompted: password123

# Check connection
pythonrag status
```

## Verify Neo4j is Running

- **Web Interface**: Open http://localhost:7474 in your browser
- **Default Credentials**: neo4j / password123

## Troubleshooting

### "Cannot connect to Neo4j"

- Ensure Neo4j is running: `docker ps` or check Neo4j Desktop
- Verify ports 7474 and 7687 are not blocked
- Check credentials in the init command

### "Docker not found" (Windows)

- Install Docker Desktop from https://www.docker.com/products/docker-desktop/
- Or use WSL2 Docker Engine (see above)
- Ensure Docker is running before using docker commands

### "WinError 10061" Connection Refused

- Neo4j is not running or not accessible
- Start Neo4j using one of the methods above
- Verify with: `pythonrag status`

### WSL2 Docker service not starting

```bash
# Manually start Docker service
sudo service docker start

# Check status
sudo service docker status
```

## Docker Commands Reference

```bash
# List running containers
docker ps

# Stop Neo4j
docker stop <container_id>

# Start existing Neo4j container
docker start <container_id>

# Remove Neo4j container (data will be lost)
docker rm -f <container_id>

# View Neo4j logs
docker logs <container_id>
```

## Persistent Data

By default, Docker containers lose data when removed. To persist data:

```bash
docker run -d \
  -p 7474:7474 -p 7687:7687 \
  -v $HOME/neo4j/data:/data \
  -v $HOME/neo4j/logs:/logs \
  -e NEO4J_AUTH=neo4j/password123 \
  neo4j:latest
```

This mounts Neo4j data to your home directory, preserving it across container restarts.
