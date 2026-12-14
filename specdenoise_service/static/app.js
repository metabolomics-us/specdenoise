/**
 * SpecDenoise Website JavaScript
 */

document.addEventListener('DOMContentLoaded', () => {
    const denoiseBtn = document.getElementById('denoise-btn');
    const resultsSection = document.getElementById('results');
    const errorSection = document.getElementById('error');
    
    // Denoise button handler
    denoiseBtn.addEventListener('click', async () => {
        await performDenoising();
    });
    
    async function performDenoising() {
        // Hide previous results/errors
        resultsSection.hidden = true;
        errorSection.hidden = true;
        
        // Disable button
        denoiseBtn.disabled = true;
        denoiseBtn.textContent = 'Processing...';
        
        try {
            // Gather input
            const precursorMz = parseFloat(document.getElementById('precursor-mz').value);
            const polarity = document.getElementById('polarity').value;
            const chargeValue = document.getElementById('charge').value;
            const charge = chargeValue ? Number(chargeValue) : null;
            const formula = document.getElementById('formula').value.trim() || null;
            const adduct = document.getElementById('adduct').value.trim() || null;
            const peaksText = document.getElementById('peaks').value.trim();
            const electronic = document.getElementById('electronic').checked;
            
            // Validate
            if (!precursorMz || precursorMz <= 0) {
                throw new Error('Please enter a valid precursor m/z');
            }
            
            if (!peaksText) {
                throw new Error('Please enter peak data');
            }
            
            // Build request
            const request = {
                precursor_mz: precursorMz,
                polarity: polarity,
                charge: charge,
                formula: formula,
                adduct: adduct,
                spectrum: peaksText,
                options: {
                    electronic: electronic,
                    strategy: 'auto'
                }
            };
            
            // Call API
            const response = await fetch('/v1/classify', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(request)
            });
            
            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || error.warnings?.[0] || 'Denoising failed');
            }
            
            const result = await response.json();
            
            // Display results
            displayResults(result);
            
        } catch (error) {
            displayError(error.message);
        } finally {
            denoiseBtn.disabled = false;
            denoiseBtn.textContent = 'Denoise Spectrum';
        }
    }
    
    function displayResults(result) {
        // Update summary stats
        document.getElementById('status').textContent = result.status;
        document.getElementById('original-count').textContent = result.original_peak_count;
        document.getElementById('retained-count').textContent = result.retained_peak_count;
        document.getElementById('removed-count').textContent = result.removed_peak_count;
        document.getElementById('intensity-fraction').textContent = 
            (result.retained_intensity_fraction * 100).toFixed(1) + '%';
        document.getElementById('runtime').textContent = result.runtime_ms.toFixed(1) + ' ms';
        
        drawSpectrum(result.decisions);

        // Display decisions table
        const decisionsBody = document.getElementById('decisions-body');
        decisionsBody.innerHTML = '';
        
        for (const decision of result.decisions) {
            const row = document.createElement('tr');
            const decisionClass = decision.retained ? 'decision-retained' : 'decision-removed';
            const decisionText = decision.retained ? 'Retained' : 'Removed';
            
            row.innerHTML = `
                <td>${decision.mz.toFixed(4)}</td>
                <td>${decision.intensity.toFixed(1)}</td>
                <td class="${decisionClass}">${decisionText}</td>
                <td>${decision.reason_text}</td>
            `;
            decisionsBody.appendChild(row);
        }
        
        // Display candidates if available
        const candidatesSection = document.getElementById('candidates-section');
        if (result.candidates && result.candidates.length > 0) {
            const candidatesBody = document.getElementById('candidates-body');
            candidatesBody.innerHTML = '';
            
            for (const candidate of result.candidates) {
                const row = document.createElement('tr');
                row.innerHTML = `
                    <td>${candidate.rank}</td>
                    <td>${candidate.formula}</td>
                    <td>${candidate.score.toFixed(3)}</td>
                    <td>${(candidate.explained_fraction * 100).toFixed(1)}%</td>
                `;
                candidatesBody.appendChild(row);
            }
            
            candidatesSection.hidden = false;
        } else {
            candidatesSection.hidden = true;
        }
        
        // Show results section
        resultsSection.hidden = false;
    }
    
    function drawSpectrum(decisions) {
        const figure = document.getElementById('spectrum-plot');
        figure.hidden = decisions.length === 0;
        if (figure.hidden) return;

        const canvas = document.getElementById('peak-chart');
        const ctx = canvas.getContext('2d');
        const left = 58;
        const right = canvas.width - 30;
        const top = 20;
        const bottom = canvas.height - 56;
        const maxMz = Math.max(...decisions.map(peak => peak.mz));
        const maxIntensity = Math.max(...decisions.map(peak => peak.intensity));

        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.strokeStyle = '#63717d';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(left, top);
        ctx.lineTo(left, bottom);
        ctx.lineTo(right, bottom);
        ctx.stroke();

        ctx.font = '18px system-ui';
        ctx.fillStyle = '#354454';
        ctx.textAlign = 'right';
        ctx.fillText(maxIntensity ? '100%' : '0%', left - 6, top + 6);
        ctx.textAlign = 'left';
        ctx.fillText('0', left, bottom + 26);
        ctx.textAlign = 'right';
        ctx.fillText(maxMz.toFixed(4), right, bottom + 26);
        ctx.textAlign = 'center';
        ctx.fillText('m/z', (left + right) / 2, canvas.height - 5);

        for (const peak of decisions) {
            const x = left + (right - left) * (peak.mz / maxMz);
            const height = maxIntensity ? (bottom - top) * (peak.intensity / maxIntensity) : 0;
            ctx.fillStyle = peak.retained ? '#005e76' : '#ab3b25';
            ctx.fillRect(x - 1, bottom - height, 2, Math.max(2, height));
        }
    }

    function displayError(message) {
        document.getElementById('error-message').textContent = message;
        errorSection.hidden = false;
    }
});