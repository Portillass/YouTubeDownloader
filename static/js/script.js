// Theme management
function changeTheme(theme) {
    document.body.className = `theme-${theme}`;
    localStorage.setItem('preferred-theme', theme);
}

// Initialize when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    // Set up initial theme
    const savedTheme = localStorage.getItem('preferred-theme') || 'blackblue';
    document.getElementById('theme').value = savedTheme;
    changeTheme(savedTheme);

    // Set up event listeners
    const downloadBtn = document.getElementById('downloadBtn');
    if (downloadBtn) {
        downloadBtn.addEventListener('click', downloadVideo);
    }
});

// Modal management
function openModal(modalId) {
    document.getElementById(modalId).style.display = 'block';
}

function closeModal(modalId) {
    document.getElementById(modalId).style.display = 'none';
}

// Close modal when clicking outside
window.onclick = function(event) {
    if (event.target.classList.contains('modal')) {
        event.target.style.display = 'none';
    }
};

// Download functionality
function downloadVideo() {
    const urlInput = document.getElementById('youtubeUrl');
    const statusDiv = document.getElementById('status');
    const downloadBtn = document.getElementById('downloadBtn');
    const url = urlInput.value.trim();

    // Reset status
    statusDiv.style.color = '';
    statusDiv.textContent = '';

    if (!url) {
        statusDiv.textContent = 'Please enter a YouTube URL';
        return;
    }

    if (!url.includes('youtube.com/') && !url.includes('youtu.be/')) {
        statusDiv.textContent = 'Please enter a valid YouTube URL';
        return;
    }

    // Disable button and show loading state
    downloadBtn.disabled = true;
    statusDiv.textContent = 'Validating YouTube URL...';

    // Create form data
    const formData = new FormData();
    formData.append('url', url);

    // Send request
    fetch('/download', {
        method: 'POST',
        body: formData
    })
    .then(function(response) {
        if (!response.ok) {
            return response.json().then(function(data) {
                throw new Error(data.error || 'Download failed');
            });
        }
        statusDiv.textContent = 'Processing video...';
        return response.blob();
    })
    .then(function(blob) {
        if (blob.size === 0) {
            throw new Error('Downloaded file is empty');
        }
        statusDiv.textContent = 'Starting download...';
        // Create download link
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.style.display = 'none';
        a.href = url;
        a.download = 'video.mp4';
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
        
        // Show success message
        statusDiv.style.color = '#4CAF50';
        statusDiv.textContent = 'Download complete! Check your downloads folder.';
        setTimeout(function() {
            statusDiv.textContent = '';
            statusDiv.style.color = '';
        }, 5000);
    })
    .catch(function(error) {
        console.error('Download error:', error);
        statusDiv.style.color = '#ff4444';
        statusDiv.textContent = 'Error: ' + error.message;
        setTimeout(function() {
            statusDiv.textContent = '';
            statusDiv.style.color = '';
        }, 5000);
    })
    .finally(function() {
        downloadBtn.disabled = false;
    });
}