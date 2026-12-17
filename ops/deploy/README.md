# SpecDenoise Deployment Guide

> **CI deploys it.** A push to `main` (the default branch since 2026-12-17; it was `work-session` before) runs `.woodpecker/deploy.yaml`, which asks the
> whiteale head over an SSH forced command to build, health-gate, swap and restart a new candidate tree (role
> `specdenoise_deploy` in fiehnlab-slurm-cluster, runbook `docs/runbooks/specdenoise.md` there). The manual steps below
> are the fallback and the description of the layout.

This document describes how to deploy the SpecDenoise platform to production.

## Prerequisites

- Ubuntu 20.04+ or similar Linux distribution
- Python 3.9+
- nginx
- systemd
- Domain name: specdenoise.metabolomics.us
- SSL certificate (Let's Encrypt or similar)

## Quick Deployment

### 1. Clone and Setup

```bash
# Clone the repository
git clone https://github.com/metabolomics-us/specdenoise.git
cd specdenoise

# Run the deployment script (as root)
sudo ./ops/deploy/deploy.sh
```

### 2. Configure Service

Edit the configuration file:

```bash
sudo nano /etc/specdenoise-service/config.yaml
```

Key settings:

```yaml
host: 127.0.0.1  # Listen only on localhost (nginx proxies)
port: 8310
max_peaks: 2000
max_batch: 50
rate_per_minute: 300
trusted_proxy: true  # Trust X-Forwarded-For headers from nginx
cors_origins:
  - "https://specdenoise.metabolomics.us"
```

### 3. Configure DNS

Add DNS record:

```
specdenoise.metabolomics.us  A  <server-ip>
```

Or use CNAME if appropriate:

```
specdenoise.metabolomics.us  CNAME  whiteale.metabolomics.us
```

### 4. Obtain SSL Certificate

Using Let's Encrypt:

```bash
sudo certbot certonly --webroot \
  -w /var/lib/letsencrypt \
  -d specdenoise.metabolomics.us
```

Or use your organization's certificate management process.

### 5. Start Service

```bash
sudo systemctl start specdenoise-service
sudo systemctl status specdenoise-service
```

### 6. Verify Deployment

```bash
# Check service status
curl http://127.0.0.1:8310/healthz

# Check via nginx
curl https://specdenoise.metabolomics.us/healthz

# View logs
sudo journalctl -u specdenoise-service -f
```

## Manual Deployment

If you prefer to deploy manually:

### 1. Create Service User

```bash
sudo groupadd -r specdenoise
sudo useradd -r -g specdenoise -d /opt/specdenoise-service -s /sbin/nologin specdenoise
```

### 2. Install Application

```bash
sudo mkdir -p /opt/specdenoise-service/app
sudo mkdir -p /opt/specdenoise-service/venv
sudo mkdir -p /etc/specdenoise-service

# Clone repository
sudo -u specdenoise git clone https://github.com/metabolomics-us/specdenoise.git /opt/specdenoise-service/app

# Setup virtual environment
sudo -u specdenoise python3 -m venv /opt/specdenoise-service/venv
sudo -u specdenoise /opt/specdenoise-service/venv/bin/pip install -r /opt/specdenoise-service/app/requirements.txt

# Install upstream dependency
sudo -u specdenoise /opt/specdenoise-service/venv/bin/pip install git+https://github.com/FanzhouKong/project_hoffman.git@main
```

### 3. Configure Service

```bash
# Copy configuration
sudo cp /opt/specdenoise-service/app/specdenoise_service/config.example.yaml /etc/specdenoise-service/config.yaml
sudo chown specdenoise:specdenoise /etc/specdenoise-service/config.yaml
sudo chmod 640 /etc/specdenoise-service/config.yaml

# Edit configuration
sudo nano /etc/specdenoise-service/config.yaml
```

### 4. Install Systemd Service

```bash
sudo cp /opt/specdenoise-service/app/ops/deploy/specdenoise-service.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable specdenoise-service
```

### 5. Configure nginx

```bash
sudo cp /opt/specdenoise-service/app/ops/deploy/nginx-specdenoise.conf /etc/nginx/conf.d/
sudo nginx -t
sudo systemctl reload nginx
```

### 6. Start Service

```bash
sudo systemctl start specdenoise-service
sudo systemctl status specdenoise-service
```

## Monitoring

### View Logs

```bash
# Service logs
sudo journalctl -u specdenoise-service -f

# Nginx access logs
sudo tail -f /var/log/nginx/specdenoise.access.log

# Nginx error logs
sudo tail -f /var/log/nginx/specdenoise.error.log
```

### Health Checks

```bash
# Local health check
curl http://127.0.0.1:8310/healthz

# Public health check
curl https://specdenoise.metabolomics.us/healthz
```

### Metrics

Monitor these metrics:

- Request rate
- Error rate
- Response latency
- Queue depth
- Worker utilization
- Memory usage
- Cache hit rate

## Updates

### Update Application

```bash
cd /opt/specdenoise-service/app
sudo -u specdenoise git pull origin main
sudo -u specdenoise /opt/specdenoise-service/venv/bin/pip install -r requirements.txt
sudo systemctl restart specdenoise-service
```

### Update Configuration

```bash
sudo nano /etc/specdenoise-service/config.yaml
sudo systemctl restart specdenoise-service
```

## Troubleshooting

### Service Won't Start

```bash
# Check status
sudo systemctl status specdenoise-service

# View logs
sudo journalctl -u specdenoise-service -n 50

# Check configuration
sudo -u specdenoise /opt/specdenoise-service/venv/bin/python -m specdenoise_service --config /etc/specdenoise-service/config.yaml
```

### Nginx Errors

```bash
# Test configuration
sudo nginx -t

# View error logs
sudo tail -f /var/log/nginx/specdenoise.error.log

# Reload nginx
sudo systemctl reload nginx
```

### SSL Certificate Issues

```bash
# Check certificate
sudo certbot certificates

# Renew certificate
sudo certbot renew

# Check nginx SSL configuration
sudo nginx -t
```

## Performance Tuning

### Increase Worker Count

Edit `/etc/specdenoise-service/config.yaml`:

```yaml
max_pending: 8  # Increase from 4
```

Restart service:

```bash
sudo systemctl restart specdenoise-service
```

### Increase Rate Limits

```yaml
rate_per_minute: 600  # Increase from 300
rate_burst: 40        # Increase from 20
```

### Memory Limits

Edit systemd service:

```bash
sudo systemctl edit specdenoise-service
```

Add:

```ini
[Service]
MemoryMax=4G
```

## Security Considerations

1. **Run as unprivileged user**: Service runs as `specdenoise` user
2. **TLS only**: All traffic through nginx with SSL/TLS
3. **Rate limiting**: 300 requests/minute per client
4. **Input validation**: All requests validated
5. **Resource limits**: Memory and CPU limits configured
6. **No secrets in code**: Configuration in separate file
7. **Regular updates**: Keep dependencies updated

## Backup

### Configuration

```bash
sudo cp /etc/specdenoise-service/config.yaml /backup/specdenoise-config-$(date +%Y%m%d).yaml
```

### Application

```bash
cd /opt/specdenoise-service/app
sudo -u specdenoise git bundle create /backup/specdenoise-$(date +%Y%m%d).bundle --all
```

## Rollback

### Rollback Application

```bash
cd /opt/specdenoise-service/app
sudo -u specdenoise git checkout <previous-commit>
sudo -u specdenoise /opt/specdenoise-service/venv/bin/pip install -r requirements.txt
sudo systemctl restart specdenoise-service
```

### Rollback Configuration

```bash
sudo cp /backup/specdenoise-config-<date>.yaml /etc/specdenoise-service/config.yaml
sudo systemctl restart specdenoise-service
```

## Support

- **Issues**: https://github.com/metabolomics-us/specdenoise/issues
- **Documentation**: https://github.com/metabolomics-us/specdenoise/blob/main/README.md
- **Email**: support@metabolomics.us

## Maintenance

### Weekly

- Check service status
- Review logs for errors
- Monitor resource usage

### Monthly

- Update dependencies
- Review security advisories
- Test backup restoration

### Quarterly

- Review performance metrics
- Update documentation
- Security audit

---

**Last Updated**: 2026-05-19  
**Version**: 1.0.0