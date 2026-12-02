document.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    const speciesId = params.get('species');

    if (speciesId && speciesData[speciesId]) {
        const data = speciesData[speciesId];

        // --- Populate Header Info ---
        document.title = `${data.name} - 生物详情`;
        document.getElementById('breadcrumb-species-name').textContent = data.name;
        
        // --- Populate Main Info ---
        document.getElementById('aquarium-location').textContent = data.location;
        const tankTypeContainer = document.getElementById('tank-type');
        if(data.tankType) {
            tankTypeContainer.innerHTML = ''; // Clear previous
            data.tankType.split(',').forEach(tagText => {
                const tag = tagText.trim();
                if (tag) {
                    const tagEl = document.createElement('span');
                    tagEl.className = 'tank-tag';
                    tagEl.textContent = tag;
                    tankTypeContainer.appendChild(tagEl);
                }
            });
        }

        const rarityContainer = document.getElementById('rarity-display');
        rarityContainer.innerHTML = '<span>稀有度:</span>'; // Clear previous stars
        for (let i = 0; i < 5; i++) {
            const star = document.createElement('i');
            star.className = `fas fa-star ${i < data.rarity ? '' : 'empty'}`;
            rarityContainer.appendChild(star);
        }
        
        document.getElementById('species-name').textContent = data.name;
        document.getElementById('species-description').innerHTML = data.description.replace(/\\n/g, '<br>');
        document.getElementById('scientific-name').textContent = data.scientificName;
        document.getElementById('english-name').textContent = data.englishName;

        // --- Populate Gallery ---
        const mainImage = document.getElementById('main-species-image');
        const thumbnailGallery = document.getElementById('thumbnail-gallery');
        let currentImageIndex = 0;
        
        function updateGallery() {
            mainImage.classList.add('fade-out');

            setTimeout(() => {
                mainImage.src = data.images[currentImageIndex];
                mainImage.classList.remove('fade-out');
            }, 300); // Match timeout with CSS transition duration
            
            // Update active thumbnail
            const thumbnails = thumbnailGallery.querySelectorAll('.thumbnail-image');
            thumbnails.forEach((thumb, index) => {
                thumb.classList.toggle('active', index === currentImageIndex);
            });
        }

        if (data.images && data.images.length > 0) {
            mainImage.src = data.images[0];
            mainImage.alt = data.name;

            // Create thumbnails
            data.images.forEach((imgSrc, index) => {
                const thumb = document.createElement('img');
                thumb.src = imgSrc;
                thumb.alt = `${data.name} 缩略图 ${index + 1}`;
                thumb.classList.add('thumbnail-image');
                if (index === 0) {
                    thumb.classList.add('active');
                }
                thumb.addEventListener('click', () => {
                    currentImageIndex = index;
                    updateGallery();
                });
                thumbnailGallery.appendChild(thumb);
            });
            
            // Gallery navigation
            document.querySelector('.gallery-nav.next').addEventListener('click', () => {
                currentImageIndex = (currentImageIndex + 1) % data.images.length;
                updateGallery();
            });

            document.querySelector('.gallery-nav.prev').addEventListener('click', () => {
                currentImageIndex = (currentImageIndex - 1 + data.images.length) % data.images.length;
                updateGallery();
            });
        }
    } else {
        // Handle case where species is not found
        const container = document.querySelector('.species-detail-container');
        container.innerHTML = '<h1>未找到该物种</h1><p>无法找到您所请求的物种信息，请返回<a href="species.html">生物图谱</a>页面。</p>';
    }
});

function getRarityText(rarityValue) {
    // ... existing code ...
} 