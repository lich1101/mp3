document.addEventListener('DOMContentLoaded', function() {
    const audioPlayer = document.getElementById('audioPlayer');
    const playBtn = document.getElementById('playBtn');
    const pauseBtn = document.getElementById('pauseBtn');
    const stopBtn = document.getElementById('stopBtn');
    
    const lyricsLines = document.querySelectorAll('.lyrics-line');
    const beatsVisualization = document.getElementById('beatsVisualization');
    const chordsDisplay = document.getElementById('chordsDisplay');
    
    let currentBeatIndex = 0;
    let currentChordIndex = 0;
    
    // Khởi tạo hiển thị beats - TẤT CẢ beats
    if (songData.beats && beatsVisualization) {
        // Hiển thị tất cả beats, nhưng có thể scroll nếu quá nhiều
        songData.beats.forEach((beat, index) => {
            const beatMarker = document.createElement('div');
            beatMarker.className = 'beat-marker';
            beatMarker.setAttribute('data-time', beat);
            beatMarker.setAttribute('data-index', index);
            beatMarker.title = `${beat.toFixed(2)}s`; // Tooltip hiển thị thời gian
            beatsVisualization.appendChild(beatMarker);
        });
        
        // Thêm thông tin tổng số beats
        const beatsInfo = document.createElement('div');
        beatsInfo.style.cssText = 'width: 100%; text-align: center; margin-top: 10px; color: #666; font-size: 0.9em;';
        beatsInfo.textContent = `Tổng cộng: ${songData.beats.length} nhịp`;
        beatsVisualization.parentElement.appendChild(beatsInfo);
    }
    
    // Khởi tạo hiển thị chords - TẤT CẢ chords
    if (songData.chords && chordsDisplay) {
        // Hiển thị tất cả chords
        songData.chords.forEach((chordData, index) => {
            const chordItem = document.createElement('div');
            chordItem.className = 'chord-item';
            chordItem.setAttribute('data-time', chordData.time);
            chordItem.setAttribute('data-index', index);
            chordItem.innerHTML = `
                <span style="font-weight: bold;">${chordData.chord}</span>
                <span class="chord-time">${chordData.time.toFixed(1)}s</span>
            `;
            chordsDisplay.appendChild(chordItem);
        });
        
        // Thêm thông tin tổng số chords
        const chordsInfo = document.createElement('div');
        chordsInfo.style.cssText = 'width: 100%; text-align: center; margin-top: 10px; color: #666; font-size: 0.9em;';
        chordsInfo.textContent = `Tổng cộng: ${songData.chords.length} hợp âm`;
        chordsDisplay.parentElement.appendChild(chordsInfo);
    }
    
    // Xử lý nút phát
    playBtn.addEventListener('click', () => {
        audioPlayer.play();
    });
    
    // Xử lý nút tạm dừng
    pauseBtn.addEventListener('click', () => {
        audioPlayer.pause();
    });
    
    // Xử lý nút dừng
    stopBtn.addEventListener('click', () => {
        audioPlayer.pause();
        audioPlayer.currentTime = 0;
        resetDisplay();
    });
    
    // Cập nhật hiển thị theo thời gian
    audioPlayer.addEventListener('timeupdate', () => {
        const currentTime = audioPlayer.currentTime;
        
        // Cập nhật lời bài hát
        updateLyrics(currentTime);
        
        // Cập nhật beats
        updateBeats(currentTime);
        
        // Cập nhật chords
        updateChords(currentTime);
    });
    
    // Khi audio kết thúc
    audioPlayer.addEventListener('ended', () => {
        resetDisplay();
    });
    
    function updateLyrics(currentTime) {
        if (!songData.lyricsTiming || songData.lyricsTiming.length === 0) {
            return;
        }
        
        const lyricsContainer = document.querySelector('.lyrics-container');
        
        // Tìm câu đang hát (currentTime nằm trong khoảng [start, end])
        let currentIndex = -1;
        for (let i = 0; i < songData.lyricsTiming.length; i++) {
            const timing = songData.lyricsTiming[i];
            if (timing && currentTime >= timing.start && currentTime <= timing.end) {
                currentIndex = i;
                break;
            }
        }
        
        // Nếu không tìm thấy câu đang hát, tìm câu gần nhất (đã qua hoặc sắp tới)
        if (currentIndex === -1) {
            // Tìm câu đã qua gần nhất
            for (let i = songData.lyricsTiming.length - 1; i >= 0; i--) {
                const timing = songData.lyricsTiming[i];
                if (timing && currentTime >= timing.end) {
                    currentIndex = i;
                    break;
                }
            }
            
            // Nếu chưa có câu nào qua, currentIndex = -1 (chưa bắt đầu)
        }
        
        // Xác định câu tiếp theo
        let nextIndex = -1;
        if (currentIndex >= 0 && currentIndex < songData.lyricsTiming.length - 1) {
            nextIndex = currentIndex + 1;
        } else if (currentIndex === -1 && songData.lyricsTiming.length > 0) {
            // Chưa bắt đầu, câu tiếp theo là câu đầu tiên
            nextIndex = 0;
        }
        
        // Cập nhật hiển thị cho tất cả các dòng
        lyricsLines.forEach((line, index) => {
            const timing = songData.lyricsTiming[index];
            if (!timing) {
                line.classList.remove('active', 'next', 'passed', 'visible');
                return;
            }
            
            // Xóa tất cả classes
            line.classList.remove('active', 'next', 'passed', 'visible');
            
            if (index === currentIndex) {
                // Câu đang hát
                line.classList.add('active', 'visible');
            } else if (index === nextIndex) {
                // Câu tiếp theo
                line.classList.add('next', 'visible');
            } else if (currentIndex >= 0 && index < currentIndex) {
                // Câu đã qua
                line.classList.add('passed');
            } else if (currentIndex === -1 && index === 0) {
                // Chưa bắt đầu, hiển thị câu đầu tiên
                line.classList.add('visible');
            }
        });
        
        // Tự động scroll đến câu đang hát (hoặc câu tiếp theo nếu chưa bắt đầu)
        const scrollToIndex = currentIndex >= 0 ? currentIndex : (nextIndex >= 0 ? nextIndex : 0);
        if (scrollToIndex >= 0 && lyricsLines[scrollToIndex] && lyricsContainer) {
            const targetLine = lyricsLines[scrollToIndex];
            const container = lyricsContainer;
            const lineTop = targetLine.offsetTop;
            const lineHeight = targetLine.offsetHeight;
            const containerHeight = container.clientHeight;
            
            // Tính toán vị trí để câu ở giữa container
            const targetScroll = lineTop - (containerHeight / 2) + (lineHeight / 2);
            
            // Smooth scroll
            container.scrollTo({
                top: Math.max(0, targetScroll),
                behavior: 'smooth'
            });
        }
    }
    
    function updateBeats(currentTime) {
        if (!songData.beats || songData.beats.length === 0) {
            return;
        }
        
        const beatMarkers = document.querySelectorAll('.beat-marker');
        
        // Tìm beat gần nhất
        let closestBeatIndex = 0;
        let minDiff = Infinity;
        
        songData.beats.forEach((beat, index) => {
            const diff = Math.abs(beat - currentTime);
            if (diff < minDiff && beat <= currentTime + 0.1) {
                minDiff = diff;
                closestBeatIndex = index;
            }
        });
        
        // Cập nhật hiển thị
        beatMarkers.forEach((marker, index) => {
            marker.classList.remove('active');
            if (index === closestBeatIndex && minDiff < 0.2) {
                marker.classList.add('active');
            }
        });
    }
    
    function updateChords(currentTime) {
        if (!songData.chords || songData.chords.length === 0) {
            return;
        }
        
        const chordItems = document.querySelectorAll('.chord-item');
        
        // Tìm chord hiện tại
        let currentChordIdx = -1;
        for (let i = songData.chords.length - 1; i >= 0; i--) {
            if (songData.chords[i].time <= currentTime) {
                currentChordIdx = i;
                break;
            }
        }
        
        // Cập nhật hiển thị
        chordItems.forEach((item, index) => {
            item.classList.remove('active');
            if (index === currentChordIdx) {
                item.classList.add('active');
            }
        });
    }
    
    function resetDisplay() {
        lyricsLines.forEach(line => {
            line.classList.remove('active', 'next', 'passed', 'visible');
        });
        
        // Hiển thị câu đầu tiên khi reset
        if (lyricsLines.length > 0) {
            lyricsLines[0].classList.add('visible');
        }
        
        // Scroll về đầu
        const lyricsContainer = document.querySelector('.lyrics-container');
        if (lyricsContainer) {
            lyricsContainer.scrollTo({
                top: 0,
                behavior: 'smooth'
            });
        }
        
        document.querySelectorAll('.beat-marker').forEach(marker => {
            marker.classList.remove('active');
        });
        
        document.querySelectorAll('.chord-item').forEach(item => {
            item.classList.remove('active');
        });
        
        currentBeatIndex = 0;
        currentChordIndex = 0;
    }
    
    // Khởi tạo: hiển thị câu đầu tiên và câu tiếp theo khi trang load
    if (lyricsLines.length > 0) {
        lyricsLines[0].classList.add('visible');
        if (lyricsLines.length > 1) {
            lyricsLines[1].classList.add('next', 'visible');
        }
    }
    
    // Scroll về đầu khi trang load
    const lyricsContainer = document.querySelector('.lyrics-container');
    if (lyricsContainer && lyricsLines.length > 0) {
        setTimeout(() => {
            lyricsContainer.scrollTo({
                top: 0,
                behavior: 'auto'
            });
        }, 100);
    }
});
