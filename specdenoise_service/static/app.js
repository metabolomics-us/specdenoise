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
        resultsSection.style.display = 'none';
        errorSection.style.display = 'none';
        
        // Disable button
        denoiseBtn.disabled = true;
        denoiseBtn.textContent = 'Processing...';
        
        try {
            // Gather input
            const precursorMz = parseFloat(document.getElementById('precursor-mz').value);
            const polarity = document.getElementById('polarity').value;
            const charge = parseInt(document.getElementById('charge').value);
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
            
            // Parse peaks
            const peaks = parsePeaks(peaksText);
            if (peaks.length === 0) {
                throw new Error('No valid peaks found in input');
            }
            
            // Build request
            const request = {
                precursor_mz: precursorMz,
                polarity: polarity,
                charge: charge,
                formula: formula,
                adduct: adduct,
                peaks: peaks,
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
                throw new Error(error.detail || 'Denoising failed');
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
    
    function parsePeaks(text) {
        const lines = text.split('\n').filter(line => line.trim());
        const peaks = [];
        
        for (const line of lines) {
            const parts = line.trim().split(/[:\s,]+/);
            if (parts.length >= 2) {
                const mz = parseFloat(parts[0]);
                const intensity = parseFloat(parts[1]);
                if (!isNaN(mz) && !isNaN(intensity) && mz > 0 && intensity >= 0) {
                    peaks.push([mz, intensity]);
                }
            }
        }
        
        return peaks;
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
            
            candidatesSection.style.display = 'block';
        } else {
            candidatesSection.style.display = 'none';
        }
        
        // Show results section
        resultsSection.style.display = 'block';
    }
    
    function displayError(message) {
        document.getElementById('error-message').textContent = message;
        errorSection.style.display = 'block';
    }
});