#!/bin/bash
# SpecDenoise deployment script
# Run on production server as root or with sudo

set -e

echo "=== SpecDenoise Production Deployment ==="
echo

# Configuration
SERVICE_USER="specdenoise"
SERVICE_GROUP="specdenoise"
APP_DIR="/opt/specdenoise-service/app"
VENV_DIR="/opt/specdenoise-service/venv"
CONFIG_DIR="/etc/specdenoise-service"
REPO_URL="https://github.com/metabolomics-us/specdenoise.git"
BRANCH="main"

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    echo "Error: This script must be run as root or with sudo"
    exit 1
fi

echo "1. Creating service user and group..."
if ! id "$SERVICE_USER" &>/dev/null; then
    groupadd -r "$SERVICE_GROUP"
    useradd -r -g "$SERVICE_GROUP" -d "$APP_DIR" -s /sbin/nologin "$SERVICE_USER"
    echo "   ✓ Created user $SERVICE_USER"
else
    echo "   ✓ User $SERVICE_USER already exists"
fi

echo "2. Creating directories..."
mkdir -p "$APP_DIR"
mkdir -p "$VENV_DIR"
mkdir -p "$CONFIG_DIR"
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$APP_DIR"
chown -R "$SERVICE_USER:$SERVICE_GROUP" "$VENV_DIR"
echo "   ✓ Directories created"

echo "3. Cloning repository..."
if [ -d "$APP_DIR/.git" ]; then
    cd "$APP_DIR"
    git fetch origin
    git checkout "$BRANCH"
    git pull origin "$BRANCH"
    echo "   ✓ Repository updated"
else
    sudo -u "$SERVICE_USER" git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
    echo "   ✓ Repository cloned"
fi

echo "4. Setting up Python virtual environment..."
sudo -u "$SERVICE_USER" python3 -m venv "$VENV_DIR"
sudo -u "$SERVICE_USER" "$VENV_DIR/bin/pip" install --upgrade pip setuptools wheel
sudo -u "$SERVICE_USER" "$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"

# Install upstream Project Hoffman
echo "   Installing Project Hoffman (upstream)..."
sudo -u "$SERVICE_USER" "$VENV_DIR/bin/pip" install git+https://github.com/FanzhouKong/project_hoffman.git@main || {
    echo "   Warning: Could not install from GitHub automatically"
    echo "   You may need to install manually: pip install specdenoise"
}
echo "   ✓ Virtual environment ready"

echo "5. Installing configuration..."
if [ ! -f "$CONFIG_DIR/config.yaml" ]; then
    cp "$APP_DIR/specdenoise_service/config.example.yaml" "$CONFIG_DIR/config.yaml"
    chown "$SERVICE_USER:$SERVICE_GROUP" "$CONFIG_DIR/config.yaml"
    chmod 640 "$CONFIG_DIR/config.yaml"
    echo "   ✓ Configuration file created"
    echo "   ⚠ Edit $CONFIG_DIR/config.yaml before starting the service"
else
    echo "   ✓ Configuration file already exists"
fi

echo "6. Installing systemd service..."
cp "$APP_DIR/ops/deploy/specdenoise-service.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable specdenoise-service
echo "   ✓ Systemd service installed"

echo "7. Installing nginx configuration..."
if [ -f "$APP_DIR/ops/deploy/nginx-specdenoise.conf" ]; then
    cp "$APP_DIR/ops/deploy/nginx-specdenoise.conf" /etc/nginx/conf.d/
    nginx -t && systemctl reload nginx
    echo "   ✓ Nginx configuration installed"
else
    echo "   ⚠ Nginx configuration not found, skipping"
fi

echo "8. Setting up DNS..."
echo "   Add this DNS record:"
echo "   specdenoise.metabolomics.us  →  $(hostname -I | awk '{print $1}')"
echo "   Or configure your DNS provider to point to this server"

echo "9. Setting up SSL certificate..."
echo "   After DNS is configured, run:"
echo "   sudo certbot certonly --webroot -w /var/lib/letsencrypt -d specdenoise.metabolomics.us"
echo "   Or use your existing certificate management process"

echo "10. Starting service..."
echo "   After configuration is complete, run:"
echo "   systemctl start specdenoise-service"
echo "   systemctl status specdenoise-service"

echo
echo "=== Deployment Complete ==="
echo
echo "Next steps:"
echo "1. Edit configuration: $CONFIG_DIR/config.yaml"
echo "2. Configure DNS: specdenoise.metabolomics.us"
echo "3. Obtain SSL certificate"
echo "4. Start service: systemctl start specdenoise-service"
echo "5. Check status: systemctl status specdenoise-service"
echo "6. View logs: journalctl -u specdenoise-service -f"
echo
echo "Service will be available at: https://specdenoise.metabolomics.us"
echo