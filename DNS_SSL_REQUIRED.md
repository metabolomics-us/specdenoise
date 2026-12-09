# SpecDenoise DNS & SSL Configuration Required

**Date**: 2026-05-19  
**Status**: ⚠️ DNS CONFIGURATION NEEDED  
**Service Status**: ✅ Running on localhost:8310

## Current Status

The SpecDenoise service is **successfully deployed and running** on kvm-node-12 (whiteale cluster), but requires DNS configuration to be accessible publicly.

### ✅ Completed

- ✅ Service installed and running on port 8310
- ✅ All API endpoints responding correctly
- ✅ Website serving HTML
- ✅ Health checks passing
- ✅ Nginx configuration removed (waiting for DNS)

### ⚠️ Blocked - Requires DNS Configuration

**Issue**: The domain `specdenoise.metabolomics.us` does not have a DNS record, which prevents:
1. SSL certificate issuance (Let's Encrypt requires DNS to resolve)
2. Public access to the service
3. Proper nginx configuration with SSL

## What's Needed

### 1. DNS Record

Add an A record to the `metabolomics.us` DNS zone:

```
specdenoise.metabolomics.us  A  128.120.143.172
```

Or if using the existing whiteale cluster IP:

```
specdenoise.metabolomics.us  A  <whiteale-cluster-ip>
```

**Note**: The exact IP should be determined by the infrastructure team. Based on the existing denoise services, it's likely:
- `128.120.143.172` (kvm-node-12)
- Or a load balancer IP if using multiple nodes

### 2. SSL Certificate

Once DNS is configured, obtain SSL certificate:

```bash
sudo certbot certonly --webroot \
  -w /var/lib/letsencrypt \
  -d specdenoise.metabolomics.us \
  --non-interactive \
  --agree-tos \
  --email admin@metabolomics.us
```

### 3. Nginx Configuration

After SSL certificate is obtained, install the full nginx configuration:

```bash
sudo cp /opt/specdenoise-service/app/ops/deploy/nginx-specdenoise.conf /etc/nginx/conf.d/
sudo nginx -t
sudo systemctl reload nginx
```

## Temporary Access

Until DNS is configured, the service is accessible only on localhost:

```bash
# On the server itself
curl http://127.0.0.1:8310/healthz

# Or via SSH tunnel from your machine
ssh -L 8310:127.0.0.1:8310 woodpecker-ci
curl http://127.0.0.1:8310/healthz
```

## Infrastructure Team Action Required

### Option 1: Add DNS Record Manually

If you have access to the DNS management interface:

1. Log into DNS management
2. Add A record: `specdenoise` → `128.120.143.172`
3. Wait for propagation (usually 5-15 minutes)
4. Run SSL certificate issuance

### Option 2: Use Existing Infrastructure Repository

If DNS is managed through `fiehnlab-slurm-cluster`:

1. Add DNS record to the appropriate inventory/hosts file
2. Run ansible playbook to propagate DNS changes
3. Run SSL certificate issuance

### Option 3: Contact Infrastructure Team

Email: ops@metabolomics.us

Request:
- Add DNS A record for `specdenoise.metabolomics.us`
- Point to whiteale cluster (kvm-node-12 or load balancer)
- Confirm propagation

## Verification Steps

After DNS is configured:

### 1. Verify DNS Resolution

```bash
# From any machine
nslookup specdenoise.metabolomics.us
# or
dig specdenoise.metabolomics.us
```

Expected: Should resolve to the whiteale cluster IP

### 2. Obtain SSL Certificate

```bash
ssh woodpecker-ci
sudo certbot certonly --webroot \
  -w /var/lib/letsencrypt \
  -d specdenoise.metabolomics.us \
  --non-interactive \
  --agree-tos \
  --email admin@metabolomics.us
```

### 3. Install Nginx Configuration

```bash
sudo cp /opt/specdenoise-service/app/ops/deploy/nginx-specdenoise.conf /etc/nginx/conf.d/
sudo nginx -t
sudo systemctl reload nginx
```

### 4. Test Public Access

```bash
# From any machine
curl https://specdenoise.metabolomics.us/healthz

# Expected response
{"status":"ok","version":"1.0.0","pending":0}
```

## Service Details

- **Service Name**: specdenoise-service
- **Port**: 8310 (localhost only)
- **Status**: Running ✅
- **Location**: /opt/specdenoise-service/
- **User**: specdenoise (unprivileged)
- **Memory**: 2GB limit
- **Current Access**: http://127.0.0.1:8310 (localhost only)

## Current Limitations

1. **No Public Access**: Service only accessible on localhost
2. **No SSL**: No HTTPS available
3. **No Domain**: Cannot use specdenoise.metabolomics.us
4. **Stub Algorithm**: Python 3.9 limitation (separate issue)

## Next Steps

### Immediate (Requires DNS Access)

1. Add DNS record for `specdenoise.metabolomics.us`
2. Wait for propagation
3. Obtain SSL certificate
4. Install nginx configuration
5. Verify public access

### Short-term

1. Upgrade Python to 3.10+ for full algorithm
2. Configure monitoring
3. Set up alerts
4. Test with real users

## Contact

- **Infrastructure**: ops@metabolomics.us
- **Application**: dev@metabolomics.us
- **Issues**: https://github.com/metabolomics-us/specdenoise/issues

## Documentation

- **Repository**: https://github.com/metabolomics-us/specdenoise
- **Deployment Guide**: `ops/deploy/README.md`
- **Nginx Config**: `ops/deploy/nginx-specdenoise.conf`

---

**Status**: Service deployed and running, awaiting DNS configuration  
**Blocker**: DNS record for specdenoise.metabolomics.us  
**Estimated Time to Complete**: 15-30 minutes after DNS is configured