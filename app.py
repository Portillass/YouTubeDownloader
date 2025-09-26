from flask import Flask, render_template, request, send_file, jsonify, Response
from pytube import YouTube
import yt_dlp
import os
import tempfile
import threading
import time
import logging
import re
import requests
import json
from urllib import parse
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 1024 * 1024 * 1024  # 1GB max file size

@app.route('/favicon.ico')
def favicon():
    return send_file('static/img/favicon.png', mimetype='image/png')

# Set up logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def extract_video_id(url):
    """Extract the video ID from a YouTube URL."""
    # Regular YouTube URL
    pattern = r'(?:v=|\/)([0-9A-Za-z_-]{11}).*'
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    return None

def download_with_yt_dlp(url, output_path):
    """Download video using yt-dlp as a fallback."""
    ydl_opts = {
        'format': 'best[ext=mp4]',
        'outtmpl': output_path,
        'quiet': True,
        'no_warnings': True
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            logger.info("Attempting download with yt-dlp...")
            info = ydl.extract_info(url, download=True)
            return info.get('title', 'video')
    except Exception as e:
        logger.error(f"yt-dlp download failed: {str(e)}")
        raise

def create_youtube_object(url):
    """Create a YouTube object with retries and proper URL formatting."""
    try:
        # Extract video ID and create clean URL
        video_id = extract_video_id(url)
        if not video_id:
            raise ValueError("Invalid YouTube URL format")
        
        clean_url = f"https://www.youtube.com/watch?v={video_id}"
        logger.info(f"Clean URL: {clean_url}")
        
        def on_progress(stream, chunk, bytes_remaining):
            total_size = stream.filesize
            bytes_downloaded = total_size - bytes_remaining
            percentage = (bytes_downloaded / total_size) * 100
            logger.info(f"Download Progress: {percentage:.2f}%")

        try:
            # First try yt-dlp
            temp_filename = f"video_{int(time.time())}.mp4"
            output_path = os.path.join(TEMP_DIR, temp_filename)
            title = download_with_yt_dlp(clean_url, output_path)
            return {'title': title, 'filepath': output_path}
        except Exception as yt_dlp_error:
            logger.error(f"yt-dlp failed, trying pytube: {str(yt_dlp_error)}")
            
            # Fallback to pytube
            for attempt in range(3):
                try:
                    yt = YouTube(
                        clean_url,
                        on_progress_callback=on_progress,
                        use_oauth=False,
                        allow_oauth_cache=False
                    )
                    # Test if we can access the streams
                    yt.streams.filter(progressive=True, file_extension='mp4')
                    return {'youtube_object': yt}
                except Exception as e:
                    logger.error(f"Attempt {attempt + 1} failed: {str(e)}")
                    if attempt == 2:  # Last attempt
                        raise
                    time.sleep(1)  # Wait before retry
                
    except Exception as e:
        logger.error(f"Error creating YouTube object: {str(e)}")
        raise

# Create a secure temporary directory for downloads
TEMP_DIR = tempfile.mkdtemp()
logger.info(f"Using temporary directory: {TEMP_DIR}")

# Dictionary to store file cleanup schedules
cleanup_schedules = {}

def schedule_cleanup(filepath, delay=60):
    """Schedule a file for deletion after the specified delay."""
    def cleanup():
        time.sleep(delay)
        try:
            if os.path.exists(filepath):
                os.remove(filepath)
        except Exception as e:
            print(f"Error cleaning up {filepath}: {e}")

    thread = threading.Thread(target=cleanup)
    thread.daemon = True
    thread.start()
    cleanup_schedules[filepath] = thread

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/validate', methods=['POST'])
def validate_url():
    """Endpoint to validate YouTube URL before attempting download"""
    try:
        url = request.form.get('url')
        if not url:
            return jsonify({'error': 'Please provide a YouTube URL'}), 400

        video_id = extract_video_id(url)
        if not video_id:
            return jsonify({'error': 'Invalid YouTube URL'}), 400

        # Try to create YouTube object to validate
        yt = create_youtube_object(url)
        
        return jsonify({
            'valid': True,
            'title': yt.title,
            'length': yt.length,
            'author': yt.author
        })
    except Exception as e:
        logger.error(f"Validation error: {str(e)}")
        return jsonify({'error': str(e)}), 400

@app.route('/download', methods=['POST'])
def download_video():
    try:
        url = request.form.get('url')
        logger.info(f"Received download request for URL: {url}")

        if not url:
            logger.error("No URL provided")
            return jsonify({'error': 'Please provide a YouTube URL'}), 400

        try:
            # Create YouTube object with enhanced error handling
            logger.info("Starting download process...")
            result = create_youtube_object(url)
            
            if 'filepath' in result:
                # yt-dlp was successful
                logger.info(f"Video downloaded successfully: {result['title']}")
                return send_file(
                    result['filepath'],
                    as_attachment=True,
                    download_name=f"{result['title']}.mp4",
                    mimetype='video/mp4'
                )
            else:
                # Using pytube
                yt = result['youtube_object']
                logger.info(f"Video title: {yt.title}")
                logger.info(f"Author: {yt.author}")
                logger.info(f"Length: {yt.length} seconds")
            
            # Set up progress callback
            def progress_callback(stream, chunk, bytes_remaining):
                total_size = stream.filesize
                bytes_downloaded = total_size - bytes_remaining
                percentage = (bytes_downloaded / total_size) * 100
                logger.info(f"Download progress: {percentage:.2f}%")
            
            logger.info(f"Video title: {yt.title}")
            logger.info("Getting available streams...")
            
            # Get all streams and log them
            all_streams = yt.streams.filter(progressive=True, file_extension='mp4')
            logger.info(f"Available streams: {[f'{s.resolution} - {s.filesize_mb}MB' for s in all_streams]}")
            
            # Get the highest resolution stream
            video = all_streams.get_highest_resolution()
            if not video:
                logger.error("Could not get highest resolution stream")
                return jsonify({'error': 'Could not get video stream'}), 400

            logger.info(f"Selected stream: {video.resolution} - {video.filesize_mb}MB")

            # Generate unique filename
            base_filename = secure_filename(yt.title)
            timestamp = int(time.time())
            filename = f"{base_filename}_{timestamp}.mp4"
            filepath = os.path.join(TEMP_DIR, filename)
            logger.info(f"Will save to: {filepath}")

            # Download the video with progress tracking
            logger.info("Starting download...")
            video.download(
                output_path=TEMP_DIR,
                filename=filename,
                skip_existing=False
            )
            logger.info("Download completed successfully")
            
            if not os.path.exists(filepath):
                logger.error(f"File not found after download: {filepath}")
                return jsonify({'error': 'Failed to save video file'}), 400
            
            # Log file size
            file_size = os.path.getsize(filepath)
            logger.info(f"Downloaded file size: {file_size} bytes")
            
            if file_size == 0:
                logger.error("Downloaded file is empty")
                return jsonify({'error': 'Downloaded file is empty'}), 400

            # Schedule file cleanup
            schedule_cleanup(filepath)
            logger.info("File cleanup scheduled")
            
            # Return the video file
            logger.info("Sending file to client")
            return send_file(
                filepath,
                as_attachment=True,
                download_name=filename,
                mimetype='video/mp4'
            )

        except Exception as youtube_error:
            logger.error(f"YouTube processing error: {str(youtube_error)}")
            raise youtube_error

    except Exception as e:
        error_message = str(e)
        logger.error(f"Download failed with error: {error_message}")
        
        if "regex_search" in error_message:
            error_message = "Invalid YouTube URL. Please provide a valid YouTube video URL."
        elif "Video unavailable" in error_message:
            error_message = "This video is unavailable. It might be private or deleted."
        return jsonify({'error': error_message}), 400

if __name__ == '__main__':
    app.run(debug=True)
