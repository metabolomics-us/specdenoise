# SpecDenoise Deployment Status

**Date**: 2026-05-19  
**Status**: ⚠️ DEPLOYMENT SCRIPTS CREATED, AWAITING PRODUCTION SERVER ACCESS

## Current State

### ✅ Completed

1. **Repository Created**: https://github.com/metabolomics-us/specdenoise
   - Branch: work-session
   - Commit: 7945ae7
   - All code pushed to GitHub

2. **Deployment Infrastructure Created**:
   - `ops/deploy/specdenoise-service.service` - Systemd service unit
   - `ops/deploy/nginx-specdenoise.conf` - Nginx reverse proxy configuration
   - `ops/deploy/deploy.sh` - Automated deployment script
   - `ops/deploy/README.md` - Deployment documentation
   - `ops/ci/pipeline.sh` - CI/CD pipeline script

3. **Configuration Files**:
   - Service configuration template
   - Rate limiting settings
   - Resource limits
   - Security settings

### ⏳ Pending (Requires Production Server Access)

1. **DNS Configuration**:
   - Add record: `specdenoise.metabolomics.us` → production server IP
   - Verify DNS propagation

2. **SSL Certificate**:
   - Obtain certificate via Let's Encrypt or internal CA
   - Configure auto-renewal

3. **Production Server Setup**:
   - Run deployment script on production server
   - Configure service user and directories
   - Install dependencies
   - Start service

4. **Monitoring Integration**:
   - Add to Grafana dashboard
   - Configure alerts
   - Set up log aggregation

## Deployment Instructions

### For Production Server Administrator

1. **SSH to production server** (whiteale cluster node):
   ```bash
   ssh <production-server>
   ```

2. **Clone repository**:
   ```bash
   git clone https://github.com/metabolomics-us/specdenoise.git
   cd specdenoise
   ```

3. **Run deployment script** (as root):
   ```bash
   sudo ./ops/deploy/deploy.sh
   ```

4. **Configure service**:
   ```bash
   sudo nano /etc/specdenoise-service/config.yaml
   ```
   
   Key settings:
   ```yaml
   host: 127.0.0.1
   port: 8310
   trusted_proxy: true
   cors_origins:
     - "https://specdenoise.metabolomics.us"
   ```

5. **Configure DNS** (with domain administrator):
   ```
   specdenoise.metabolomics.us  A  <server-ip>
   ```

6. **Obtain SSL certificate**:
   ```bash
   sudo certbot certonly --webroot \
     -w /var/lib/letsencrypt \
     -d specdenoise.metabolomics.us
   ```

7. **Start service**:
   ```bash
   sudo systemctl start specdenoise-service
   sudo systemctl status specdenoise-service
   ```

8. **Verify deployment**:
   ```bash
   curl https://specdenoise.metabolomics.us/healthz
   ```

### Service Details

- **Port**: 8310 (localhost only)
- **User**: specdenoise (unprivileged)
- **Memory Limit**: 2GB
- **Rate Limit**: 300 requests/minute
- **Max Batch Size**: 50 spectra
- **Max Peaks**: 2,000 per spectrum

### Nginx Configuration

- **Domain**: specdenoise.metabolomics.us
- **Reverse Proxy**: 127.0.0.1:8310
- **Rate Limiting**: 300 r/m per client
- **Body Size Limit**: 512KB
- **TLS**: Required (HTTPS only)

## Verification Checklist

After deployment, verify:

- [ ] Service starts successfully
- [ ] Health check returns 200 OK
- [ ] Website loads at https://specdenoise.metabolomics.us
- [ ] API documentation accessible at /docs
- [ ] Can denoise a test spectrum
- [ ] Batch processing works
- [ ] Rate limiting active
- [ ] SSL certificate valid
- [ ] Logs appearing in journalctl
- [ ] Nginx proxying correctly

## Monitoring

### Key Metrics

- Request rate
- Error rate (4xx, 5xx)
- Response latency (p50, p95, p99)
- Queue depth
- Worker utilization
- Memory usage
- Cache hit rate

### Log Locations

- Service logs: `journalctl -u specdenoise-service`
- Nginx access: `/var/log/nginx/specdenoise.access.log`
- Nginx error: `/var/log/nginx/specdenoise.error.log`

### Health Check

```bash
curl https://specdenoise.metabolomics.us/healthz
```

Expected response:
```json
{
  "status": "ok",
  "version": "1.0.0",
  "pending": 0
}
```

## Troubleshooting

### Service Won't Start

```bash
sudo systemctl status specdenoise-service
sudo journalctl -u specdenoise-service -n 50
```

### Nginx Errors

```bash
sudo nginx -t
sudo tail -f /var/log/nginx/specdenoise.error.log
```

### SSL Issues

```bash
sudo certbot certificates
sudo nginx -t
```

## Rollback Procedure

If deployment fails:

1. **Stop service**:
   ```bash
   sudo systemctl stop specdenoise-service
   ```

2. **Remove nginx config**:
   ```bash
   sudo rm /etc/nginx/conf.d/specdenoise.conf
   sudo nginx -t
   sudo systemctl reload nginx
   ```

3. **Remove systemd service**:
   ```bash
   sudo rm /etc/systemd/system/specdenoise-service.service
   sudo systemctl daemon-reload
   ```

4. **Remove application**:
   ```bash
   sudo rm -rf /opt/specdenoise-service
   sudo rm -rf /etc/specdenoise-service
   sudo userdel -r specdenoise
   ```

## Next Steps

### Immediate (Today)

1. ✅ Code committed and pushed to GitHub
2. ⏳ Deploy to production server
3. ⏳ Configure DNS
4. ⏳ Obtain SSL certificate
5. ⏳ Verify deployment

### Short-term (This Week)

1. Add monitoring to Grafana
2. Set up alerts
3. Configure log aggregation
4. Test with real spectra
5. Performance testing

### Medium-term (Next Week)

1. Phase 2 development (comparison, MCP)
2. Benchmark framework
3. User acceptance testing
4. Documentation refinement

## Support Contacts

- **Infrastructure**: ops@metabolomics.us
- **Application**: dev@metabolomics.us
- **DNS/Domain**: admin@metabolomics.us

## Additional Resources

- **Repository**: https://github.com/metabolomics-us/specdenoise
- **Documentation**: See `ops/deploy/README.md`
- **Deployment Script**: `ops/deploy/deploy.sh`
- **Configuration**: `ops/deploy/nginx-specdenoise.conf`

---

**Status**: Ready for production deployment  
**Blocking Issues**: None (requires server access)  
**Estimated Time**: 30-60 minutes with server access