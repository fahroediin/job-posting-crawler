/**
 * Job Crawlers Web Dashboard JavaScript (Wise-Inspired UI)
 */

let state = {
  currentRunFile: 'latest',
  activePlatform: 'all',
  dateFilter: 'all',
  searchQuery: '',
  currentPage: 1,
  perPage: 12,
  totalPages: 1,
  jobsList: [],
  searchTimeout: null,
  pollInterval: null
};

document.addEventListener('DOMContentLoaded', () => {
  loadDashboardData();
  checkCrawlStatus();
});

/**
 * Initial Dashboard Data Loader
 */
async function loadDashboardData() {
  await fetchRunFiles();
  await fetchStats();
  await fetchJobs();
}

function onDateFilterChange() {
  const selectEl = document.getElementById('dateFilterSelect');
  if (selectEl) {
    state.dateFilter = selectEl.value;
    state.currentPage = 1;
    fetchJobs();
  }
}

/**
 * Fetch list of historical combined crawl files
 */
async function fetchRunFiles() {
  try {
    const res = await fetch('/api/runs');
    const data = await res.json();

    if (data.success && data.runs) {
      const selectEl = document.getElementById('runFileSelect');
      selectEl.innerHTML = '<option value="latest">Crawl Terbaru (Latest)</option>';

      data.runs.forEach(run => {
        const opt = document.createElement('option');
        opt.value = run.filename;
        const isLatestTag = run.is_latest ? ' (Terbaru)' : '';
        opt.textContent = `${run.formatted_date} - ${run.job_count} Jobs${isLatestTag}`;
        if (state.currentRunFile === run.filename) {
          opt.selected = true;
        }
        selectEl.appendChild(opt);
      });
    }
  } catch (err) {
    console.error('Error fetching run files:', err);
  }
}

/**
 * Fetch Aggregate Stats for KPI Cards
 */
async function fetchStats() {
  try {
    const res = await fetch(`/api/stats?file=${encodeURIComponent(state.currentRunFile)}`);
    const data = await res.json();

    if (data.success) {
      document.getElementById('kpiTotalJobs').textContent = (data.total_jobs || 0).toLocaleString();
      
      const platformsCount = Object.keys(data.platform_breakdown || {}).length;
      document.getElementById('kpiPlatformsCount').textContent = platformsCount || 0;

      if (data.top_companies && data.top_companies.length > 0) {
        document.getElementById('kpiTopCompany').textContent = data.top_companies[0].name;
        document.getElementById('kpiTopCompanySub').textContent = `${data.top_companies[0].count} lowongan aktif`;
      } else {
        document.getElementById('kpiTopCompany').textContent = '-';
        document.getElementById('kpiTopCompanySub').textContent = 'Belum ada data';
      }

      document.getElementById('kpiFilename').textContent = data.filename || 'all_jobs_latest.json';

      // Parse timestamp from filename
      if (data.filename) {
        const parts = data.filename.replace('all_jobs_', '').replace('.json', '').split('_');
        if (parts.length === 2 && parts[0].length === 8) {
          const d = parts[0];
          document.getElementById('kpiLastUpdated').textContent = `${d.substring(6,8)}/${d.substring(4,6)}/${d.substring(0,4)}`;
        } else {
          document.getElementById('kpiLastUpdated').textContent = 'Terbaru';
        }
      }
    }
  } catch (err) {
    console.error('Error fetching stats:', err);
  }
}

/**
 * Fetch Jobs List with Filters & Pagination
 */
async function fetchJobs() {
  const gridEl = document.getElementById('jobsGrid');
  gridEl.innerHTML = `
    <div class="empty-state">
      <div class="spinner" style="margin: 0 auto 16px auto;"></div>
      <p>Memuat lowongan pekerjaan...</p>
    </div>
  `;

  try {
    const params = new URLSearchParams({
      file: state.currentRunFile,
      search: state.searchQuery,
      platform: state.activePlatform,
      date_filter: state.dateFilter,
      page: state.currentPage,
      per_page: state.perPage
    });

    const res = await fetch(`/api/jobs?${params.toString()}`);
    const data = await res.json();

    if (data.success) {
      state.jobsList = data.jobs || [];
      state.totalPages = data.total_pages || 1;
      state.currentPage = data.page || 1;

      renderJobsGrid(state.jobsList);
      renderPagination(data.total_filtered, data.page, data.per_page, data.total_pages);
    }
  } catch (err) {
    console.error('Error fetching jobs:', err);
    gridEl.innerHTML = `
      <div class="empty-state">
        <h3>Gagal memuat data</h3>
        <p style="color: var(--mute);">Terjadi kesalahan koneksi ke server API.</p>
      </div>
    `;
  }
}

/**
 * Render Jobs Cards Grid
 */
function renderJobsGrid(jobs) {
  const gridEl = document.getElementById('jobsGrid');

  if (!jobs || jobs.length === 0) {
    gridEl.innerHTML = `
      <div class="empty-state">
        <h3 style="font-weight: 800; margin-bottom: 8px;">Tidak Ada Lowongan Ditemukan</h3>
        <p style="color: var(--mute);">Coba ubah kata kunci pencarian atau filter platform Anda.</p>
      </div>
    `;
    return;
  }

  gridEl.innerHTML = '';

  jobs.forEach((job, index) => {
    const card = document.createElement('div');
    card.className = 'job-card';

    const platformClass = getPlatformBadgeClass(job.platform);
    const salaryText = (job.salary && job.salary !== 'Negotiable') ? job.salary : 'Gaji Negotiable';
    const descText = (job.description || 'Tidak ada deskripsi rinci tersedia. Klik detail untuk melihat informasi selengkapnya.').replace(/<[^>]*>?/gm, '');

    card.innerHTML = `
      <div>
        <div class="job-header">
          <span class="job-platform-badge ${platformClass}">${escapeHtml(job.platform || 'General')}</span>
        </div>
        <h3 class="job-title">${escapeHtml(job.title || 'Untitled Position')}</h3>
        <div class="job-company">${escapeHtml(job.company || 'Unknown Company')}</div>
        
        <div class="job-meta-row">
          <span class="job-meta-item">${escapeHtml(job.location || 'Indonesia')}</span>
        </div>

        <div class="salary-tag">${escapeHtml(salaryText)}</div>

        <p class="job-desc-snippet">${escapeHtml(descText)}</p>
      </div>

      <div class="job-footer">
        <span class="job-date">${escapeHtml(job.posted_date || 'Terbaru')}</span>
        <button class="btn btn-secondary" style="padding: 6px 14px; font-size: 13px;" onclick="openJobDetailModal(${index})">
          Detail Pekerjaan
        </button>
      </div>
    `;

    gridEl.appendChild(card);
  });
}

/**
 * Helper to get CSS Badge Class per platform
 */
function getPlatformBadgeClass(platform) {
  if (!platform) return 'badge-default';
  const p = platform.toLowerCase();
  if (p.includes('linkedin')) return 'badge-linkedin';
  if (p.includes('glints')) return 'badge-glints';
  if (p.includes('jobstreet')) return 'badge-jobstreet';
  if (p.includes('indeed')) return 'badge-indeed';
  if (p.includes('kalibrr')) return 'badge-kalibrr';
  if (p.includes('dealls')) return 'badge-dealls';
  if (p.includes('kitalulus')) return 'badge-kitalulus';
  if (p.includes('karirhub')) return 'badge-karirhub';
  if (p.includes('kupu')) return 'badge-kupu';
  return 'badge-default';
}

/**
 * Pagination Renderer
 */
function renderPagination(totalFiltered, page, perPage, totalPages) {
  const section = document.getElementById('paginationSection');
  if (totalFiltered === 0) {
    section.style.display = 'none';
    return;
  }

  section.style.display = 'flex';
  const start = (page - 1) * perPage + 1;
  const end = Math.min(page * perPage, totalFiltered);

  document.getElementById('paginationInfo').textContent = `Menampilkan ${start} - ${end} dari ${totalFiltered} lowongan`;

  document.getElementById('prevPageBtn').disabled = (page <= 1);
  document.getElementById('nextPageBtn').disabled = (page >= totalPages);
}

function changePage(delta) {
  state.currentPage += delta;
  fetchJobs();
}

/**
 * Live Search Debounce
 */
function debounceSearch() {
  clearTimeout(state.searchTimeout);
  state.searchTimeout = setTimeout(() => {
    state.searchQuery = document.getElementById('searchInput').value.trim();
    state.currentPage = 1;
    fetchJobs();
  }, 350);
}

/**
 * Filter Platform Pills Click
 */
function filterPlatform(platformName, el) {
  const pills = document.querySelectorAll('.platform-pill');
  pills.forEach(p => p.classList.remove('active'));
  el.classList.add('active');

  state.activePlatform = platformName;
  state.currentPage = 1;
  fetchJobs();
}

/**
 * Dropdown Run File Select Change
 */
function onRunFileChange() {
  const selectEl = document.getElementById('runFileSelect');
  state.currentRunFile = selectEl.value;
  state.currentPage = 1;
  fetchStats();
  fetchJobs();
}

/**
 * Open Job Detail Modal
 */
function openJobDetailModal(index) {
  const job = state.jobsList[index];
  if (!job) return;

  const modal = document.getElementById('jobDetailModal');
  const badgeEl = document.getElementById('modalPlatformBadge');
  badgeEl.textContent = (job.platform || 'General').toUpperCase();
  badgeEl.className = `job-platform-badge ${getPlatformBadgeClass(job.platform)}`;

  document.getElementById('modalJobTitle').textContent = job.title || 'Untitled Position';
  document.getElementById('modalJobCompany').textContent = job.company || 'Unknown Company';
  document.getElementById('modalSalary').textContent = (job.salary && job.salary !== 'Negotiable') ? job.salary : 'Gaji Negotiable';
  document.getElementById('modalLocation').textContent = job.location || 'Indonesia';
  document.getElementById('modalPostedDate').textContent = `Posted: ${job.posted_date || 'Terbaru'}`;
  document.getElementById('modalDescription').textContent = job.description || 'Tidak ada deskripsi tambahan tersedia.';

  const applyBtn = document.getElementById('modalApplyBtn');
  if (job.job_url) {
    applyBtn.href = job.job_url;
    applyBtn.style.display = 'inline-flex';
  } else {
    applyBtn.style.display = 'none';
  }

  modal.classList.add('active');
  document.body.style.overflow = 'hidden';
}

function closeJobDetailModal() {
  const modal = document.getElementById('jobDetailModal');
  if (modal) modal.classList.remove('active');
  document.body.style.overflow = '';
}

/**
 * Trigger Crawler Modal Handlers
 */
function openTriggerModal() {
  const modal = document.getElementById('triggerCrawlModal');
  if (modal) modal.classList.add('active');
  document.body.style.overflow = 'hidden';
}

function closeTriggerModal() {
  const modal = document.getElementById('triggerCrawlModal');
  if (modal) modal.classList.remove('active');
  document.body.style.overflow = '';
}

/**
 * Close modal when clicking outside on overlay backdrop
 */
function closeModalOnOverlay(event, modalId) {
  if (event.target.id === modalId) {
    if (modalId === 'jobDetailModal') closeJobDetailModal();
    if (modalId === 'triggerCrawlModal') closeTriggerModal();
  }
}

// Global keydown handler for Escape key
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    closeJobDetailModal();
    closeTriggerModal();
  }
});

/**
 * Toggle Select All Platforms Master Checkbox
 */
function toggleAllPlatforms(checked) {
  const checkboxes = document.querySelectorAll('input[name="crawlPlatforms"]');
  checkboxes.forEach(cb => {
    cb.checked = checked;
  });
}

function onPlatformCheckboxChange() {
  const checkboxes = document.querySelectorAll('input[name="crawlPlatforms"]');
  const masterCb = document.getElementById('selectAllPlatforms');
  if (!masterCb) return;

  const total = checkboxes.length;
  const checkedCount = Array.from(checkboxes).filter(cb => cb.checked).length;

  masterCb.checked = (total > 0 && total === checkedCount);
  masterCb.indeterminate = (checkedCount > 0 && checkedCount < total);
}

let wasCrawlingRunning = false;

async function handleStartCrawl(event) {
  event.preventDefault();

  const keywords = document.getElementById('crawlKeywords').value.trim();
  const location = document.getElementById('crawlLocation').value.trim();
  const pages = parseInt(document.getElementById('crawlPages').value) || 2;
  const time_filter = (document.getElementById('crawlTimeFilter') && document.getElementById('crawlTimeFilter').value) || '24h';
  const details = document.getElementById('crawlDetails').checked;

  const checkedBoxes = document.querySelectorAll('input[name="crawlPlatforms"]:checked');
  const selectedPlatforms = Array.from(checkedBoxes).map(cb => cb.value);

  if (selectedPlatforms.length === 0) {
    showToast('Peringatan', 'Harap pilih minimal 1 platform!', 'error');
    return;
  }

  const logBox = document.getElementById('crawlStatusLog');
  const logTitle = document.getElementById('crawlLogStatusTitle');
  const logMsg = document.getElementById('crawlLogMessage');
  const startBtn = document.getElementById('startCrawlBtn');

  logBox.style.display = 'block';
  logTitle.textContent = 'Mengirim Perintah Crawling...';
  logMsg.textContent = 'Menghubungkan ke server background worker...';
  if (startBtn) {
    startBtn.disabled = true;
    startBtn.textContent = 'Memproses...';
    startBtn.style.opacity = '0.6';
    startBtn.style.cursor = 'not-allowed';
  }

  try {
    const res = await fetch('/api/trigger-crawl', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        keywords,
        location,
        pages,
        time_filter,
        details,
        platforms: selectedPlatforms
      })
    });

    const data = await res.json();

    if (data.success) {
      logTitle.textContent = 'Crawling Berjalan di Background';
      logMsg.textContent = data.message;
      showToast('Crawling Dimulai', `Crawling background berjalan untuk ${selectedPlatforms.length} platform.`, 'success');

      startPollingCrawlStatus();
    } else {
      logTitle.textContent = 'Gagal Memulai Crawling';
      logMsg.textContent = data.message || 'Terjadi kesalahan pada server.';
      showToast('Gagal', data.message || 'Gagal memulai crawling.', 'error');
      if (startBtn) {
        startBtn.disabled = false;
        startBtn.textContent = 'Mulai';
        startBtn.style.opacity = '1';
        startBtn.style.cursor = 'pointer';
      }
    }
  } catch (err) {
    logTitle.textContent = 'Error Koneksi Server';
    logMsg.textContent = err.message;
    showToast('Error', err.message, 'error');
    if (startBtn) {
      startBtn.disabled = false;
      startBtn.textContent = 'Mulai';
      startBtn.style.opacity = '1';
      startBtn.style.cursor = 'pointer';
    }
  }
}

function startPollingCrawlStatus() {
  if (state.pollInterval) clearInterval(state.pollInterval);
  pollCrawlStatus();
  state.pollInterval = setInterval(pollCrawlStatus, 2500);
}

async function pollCrawlStatus() {
  try {
    const res = await fetch('/api/crawl-status');
    const data = await res.json();

    if (data.success && data.state) {
      const stateObj = data.state;
      updateCrawlingUIState(stateObj);
    }
  } catch (err) {
    console.error('Error polling crawl status:', err);
  }
}

async function checkCrawlStatus() {
  startPollingCrawlStatus();
}

/**
 * Update UI states (Navbar status pill, Top banner, Modal log, Progress bar, Checklist, Terminal Console)
 */
function updateCrawlingUIState(stateObj) {
  const statusPill = document.querySelector('.status-pill');
  const bgBanner = document.getElementById('bgCrawlBanner');
  const bannerText = document.getElementById('bannerText');

  const logBox = document.getElementById('crawlStatusLog');
  const logTitle = document.getElementById('crawlLogStatusTitle');
  const logMsg = document.getElementById('crawlLogMessage');
  const startBtn = document.getElementById('startCrawlBtn');

  const progressBarFill = document.getElementById('crawlProgressBarFill');
  const progressPercentText = document.getElementById('crawlProgressPercent');
  const checklistGrid = document.getElementById('crawlPlatformChecklist');
  const consoleLogEl = document.getElementById('crawlLiveLogsConsole');

  const totalPlatforms = stateObj.total_platforms_count || (stateObj.platforms || []).length || 1;
  const completedPlatforms = stateObj.completed_platforms_count || 0;
  const pct = Math.min(100, Math.round((completedPlatforms / totalPlatforms) * 100));

  if (stateObj.is_running || (stateObj.logs && stateObj.logs.length > 0)) {
    if (logBox) logBox.style.display = 'block';
  }

  // Update Progress Bar & Percent
  if (progressBarFill) progressBarFill.style.width = `${pct}%`;
  if (progressPercentText) progressPercentText.textContent = `${pct}%`;

  // Update Real-Time Dark Terminal Console
  if (consoleLogEl && stateObj.logs) {
    consoleLogEl.textContent = stateObj.logs.join('\n');
    consoleLogEl.scrollTop = consoleLogEl.scrollHeight; // Auto-scroll to bottom
  }

  // Update Live Platform Checklist Grid
  if (checklistGrid && stateObj.platforms) {
    checklistGrid.innerHTML = '';
    stateObj.platforms.forEach(p => {
      const pKey = p.toLowerCase();
      const pInfo = (stateObj.platform_statuses && stateObj.platform_statuses[pKey]) || { status: 'pending', jobs: 0 };
      
      let badgeBg = 'background: var(--canvas); color: var(--mute); border: 1px solid rgba(14,15,12,0.1);';
      let statusTag = '[Menunggu]';
      let labelText = `${p.toUpperCase()}`;

      if (pInfo.status === 'running') {
        badgeBg = 'background: var(--ink); color: var(--primary); border: 1px solid var(--primary);';
        statusTag = '[Proses]';
        labelText = `${p.toUpperCase()} (${statusTag})`;
      } else if (pInfo.status === 'success') {
        badgeBg = 'background: var(--primary-pale); color: var(--positive-deep); border: 1px solid var(--primary-neutral);';
        statusTag = `[${pInfo.jobs} job]`;
        labelText = `${p.toUpperCase()} ${statusTag}`;
      } else if (pInfo.status === 'empty') {
        badgeBg = 'background: var(--canvas); color: var(--ink); border: 1px solid rgba(14,15,12,0.2);';
        statusTag = '[Kosong]';
        labelText = `${p.toUpperCase()} ${statusTag}`;
      } else if (pInfo.status === 'error') {
        badgeBg = 'background: #fde8e8; color: var(--negative); border: 1px solid #f8b4b4;';
        statusTag = '[Error]';
        labelText = `${p.toUpperCase()} ${statusTag}`;
      }

      const item = document.createElement('div');
      item.style.cssText = `${badgeBg} font-size: 11px; font-weight: 700; padding: 6px 10px; border-radius: var(--radius-md); display: flex; align-items: center; justify-content: center; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; transition: all 0.2s;`;
      item.innerHTML = `<span>${escapeHtml(labelText)}</span>`;
      checklistGrid.appendChild(item);
    });
  }

  if (stateObj.is_running) {
    wasCrawlingRunning = true;

    // Update Status Pill in Navbar to Animated Lime Glow Pill
    if (statusPill) {
      statusPill.className = 'status-pill crawling';
      statusPill.innerHTML = `
        <span class="spinner-mini"></span>
        <span>Crawling Background: ${escapeHtml(stateObj.keywords || 'Running')} (${completedPlatforms}/${totalPlatforms} Platform)</span>
      `;
    }

    // Display Floating Top Banner
    if (bgBanner) {
      bgBanner.style.display = 'flex';
      bannerText.textContent = `Crawler sedang memproses lowongan '${escapeHtml(stateObj.keywords || '')}' (${completedPlatforms}/${totalPlatforms} platform selesai, ${stateObj.jobs_crawled || 0} job terkumpul)...`;
    }

    // Modal Updates
    if (logTitle) logTitle.textContent = `Crawling Sedang Berlangsung (${pct}%)`;
    if (logMsg) logMsg.textContent = stateObj.message;
    if (startBtn) {
      startBtn.disabled = true;
      startBtn.textContent = 'Memproses...';
      startBtn.style.opacity = '0.6';
      startBtn.style.cursor = 'not-allowed';
    }

  } else {
    // Reset Navbar Status Pill to Idle
    if (statusPill) {
      statusPill.className = 'status-pill';
      statusPill.innerHTML = `
        <span class="status-dot pulse"></span>
        <span id="cronStatusText">Cron Daily Active</span>
      `;
    }

    // Hide Floating Top Banner
    if (bgBanner) {
      bgBanner.style.display = 'none';
    }

    if (startBtn) {
      startBtn.disabled = false;
      startBtn.textContent = 'Mulai';
      startBtn.style.opacity = '1';
      startBtn.style.cursor = 'pointer';
    }

    // If it was running and just finished!
    if (wasCrawlingRunning) {
      wasCrawlingRunning = false;

      if (stateObj.status === 'success') {
        if (logTitle) logTitle.textContent = 'Crawling Selesai (100%)';
        if (logMsg) logMsg.textContent = stateObj.message;
        if (progressBarFill) progressBarFill.style.width = '100%';
        if (progressPercentText) progressPercentText.textContent = '100%';

        playNotificationSound();
        showToast('Crawling Selesai', `${stateObj.message}`, 'success');

        setTimeout(() => {
          closeTriggerModal();
          state.currentRunFile = 'latest';
          loadDashboardData();
        }, 2000);
      } else if (stateObj.status === 'error') {
        if (logTitle) logTitle.textContent = 'Crawling Gagal';
        if (logMsg) logMsg.textContent = stateObj.message;

        showToast('Crawling Gagal', stateObj.message, 'error');
      }
    }
  }
}

/**
 * Toast Notification System
 */
function showToast(title, message, type = 'success') {
  const container = document.getElementById('toastContainer');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerHTML = `
    <div>
      <div class="toast-title">${escapeHtml(title)}</div>
      <div class="toast-message">${escapeHtml(message)}</div>
    </div>
  `;

  container.appendChild(toast);

  // Trigger animation
  setTimeout(() => toast.classList.add('show'), 10);

  // Auto remove after 4.5s
  setTimeout(() => {
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 400);
  }, 4500);
}

/**
 * Play subtle chime notification sound via Web Audio API
 */
function playNotificationSound() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    const ctx = new AudioContext();

    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15); // A5

    gain.gain.setValueAtTime(0.15, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.35);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch (err) {
    console.log('Audio notification skipped');
  }
}

/**
 * Utility: HTML Escape
 */
function escapeHtml(str) {
  if (typeof str !== 'string') return str;
  return str.replace(/[&<>"']/g, function(m) {
    return {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;'
    }[m];
  });
}

