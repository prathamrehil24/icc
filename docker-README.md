# Docker Setup Guide

This document explains how to run the ICC XML Converter using Docker and Docker Compose.

## Prerequisites

- Docker Engine 20.10+
- Docker Compose V2 (comes with Docker Desktop)
- At least 4GB RAM allocated to Docker

## Quick Start

### 1. Environment Configuration

Copy the example environment file and configure it:

```bash
cp .env.example .env
```

Edit `.env` and set your API keys and configuration:
- `OPENAI_API_KEY`: Your OpenAI API key (required)
- `OPENAI_BASE_URL`: Your API base URL (optional)
- `AI_MODEL`: AI model to use (default: gpt-4-mini)

### 2. Build and Run (Production)

Build and start all services:

```bash
docker-compose up -d
```

This will:
- Build the backend (FastAPI) image
- Build the frontend (React) image
- Start both services
- Create necessary volumes and networks

### 3. Access the Application

- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Documentation**: http://localhost:8000/docs

## Development Mode

For development with hot-reloading:

```bash
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up
```

This mounts your source code into the containers, enabling live updates without rebuilding.

## Common Commands

### View logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f backend
docker-compose logs -f frontend
```

### Restart services

```bash
# All services
docker-compose restart

# Specific service
docker-compose restart backend
```

### Stop services

```bash
docker-compose down
```

### Stop and remove volumes (clears data)

```bash
docker-compose down -v
```

### Rebuild images

```bash
# Rebuild all
docker-compose build

# Rebuild specific service
docker-compose build backend
```

## Service Architecture

### Backend (FastAPI)
- **Port**: 8000
- **Base Image**: python:3.11-slim
- **Package Manager**: Poetry
- **Data Persistence**: 
  - `/app/uploads` - Uploaded XML files
  - `/app/outputs` - Converted XML files
  - `/app/logs` - Application logs
  - `/app/cache` - Classification cache
  - `/app/backend` - SQLite database

### Frontend (React + Vite)
- **Port**: 3000 (nginx serving static files)
- **Base Image**: node:20-alpine (build), nginx:alpine (runtime)
- **API Proxy**: Configured to proxy `/api` requests to backend

## Database Options

### SQLite (Default)

The default configuration uses SQLite, which is suitable for development and small deployments.

### PostgreSQL (Production Recommended)

For production use, uncomment the PostgreSQL service in `docker-compose.yml`:

1. Uncomment the `db` service section
2. Uncomment the `postgres-data` volume
3. Update backend environment variable:
   ```yaml
   - DATABASE_URL=postgresql+asyncpg://iccuser:iccpass@db:5432/iccxml
   ```
4. Add database credentials to `.env`:
   ```bash
   POSTGRES_USER=iccuser
   POSTGRES_PASSWORD=your_secure_password
   POSTGRES_DB=iccxml
   ```

## Troubleshooting

### Container fails to start

Check logs:
```bash
docker-compose logs backend
```

### Port already in use

Change ports in `docker-compose.yml`:
```yaml
ports:
  - "8001:8000"  # Use port 8001 instead of 8000
```

### Permission issues with volumes

Ensure the host directories exist and have correct permissions:
```bash
mkdir -p uploads outputs logs cache
chmod -R 755 uploads outputs logs cache
```

### Backend health check failing

The backend requires a few seconds to start. Wait 30-40 seconds after starting. If it still fails:

```bash
docker-compose exec backend curl http://localhost:8000/api/v1/health
```

### Database migrations

Run migrations manually:

```bash
docker-compose exec backend alembic upgrade head
```

## Performance Tuning

### Resource Limits

Add resource limits in `docker-compose.yml`:

```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

### Scaling

Scale backend workers:

```bash
docker-compose up -d --scale backend=3
```

## Security Considerations

1. **Never commit `.env` files** - They contain secrets
2. **Use strong passwords** for PostgreSQL
3. **Enable HTTPS** in production using a reverse proxy (nginx/traefik)
4. **Regular updates** - Keep base images updated:
   ```bash
   docker-compose pull
   docker-compose up -d
   ```

## Production Deployment

For production deployments:

1. Use PostgreSQL instead of SQLite
2. Set up proper logging (ELK stack, CloudWatch, etc.)
3. Configure backups for volumes
4. Use Docker secrets for sensitive data
5. Set up a reverse proxy with SSL (nginx/traefik)
6. Configure monitoring and alerting
7. Set `DEBUG=false` in `.env`

## Backup and Restore

### Backup volumes

```bash
# Backup uploads
docker run --rm -v xml1-2_3_uploads:/data -v $(pwd):/backup alpine tar czf /backup/uploads-backup.tar.gz /data

# Backup database
docker-compose exec backend sqlite3 /app/backend/icc_xml.db ".backup '/app/backup.db'"
docker cp icc-xml-backend:/app/backup.db ./backup-$(date +%Y%m%d).db
```

### Restore volumes

```bash
# Restore uploads
docker run --rm -v xml1-2_3_uploads:/data -v $(pwd):/backup alpine tar xzf /backup/uploads-backup.tar.gz -C /
```

## Support

For issues and questions:
- Check logs: `docker-compose logs -f`
- Verify configuration: `docker-compose config`
- Review health status: `docker-compose ps`
