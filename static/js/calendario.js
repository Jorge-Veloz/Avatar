(function () {
  const STORAGE_KEY = 'asistente-energia-calendar-events';
  const WEEKDAYS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
  const MONTHS = [
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
  ];

  const elements = {
    monthLabel: document.getElementById('monthLabel'),
    weekdayRow: document.getElementById('weekdayRow'),
    calendarGrid: document.getElementById('calendarGrid'),
    selectedDateLabel: document.getElementById('selectedDateLabel'),
    formTitle: document.getElementById('formTitle'),
    dayEventsTitle: document.getElementById('dayEventsTitle'),
    eventsCounter: document.getElementById('eventsCounter'),
    eventsList: document.getElementById('eventsList'),
    eventForm: document.getElementById('eventForm'),
    eventId: document.getElementById('eventId'),
    title: document.getElementById('title'),
    date: document.getElementById('date'),
    time: document.getElementById('time'),
    label: document.getElementById('label'),
    notes: document.getElementById('notes'),
    saveButton: document.getElementById('saveButton'),
    clearButton: document.getElementById('clearButton'),
    deleteButton: document.getElementById('deleteButton'),
    prevMonth: document.getElementById('prevMonth'),
    nextMonth: document.getElementById('nextMonth'),
    todayButton: document.getElementById('todayButton')
  };

  let currentMonth = startOfMonth(new Date());
  let selectedDate = formatDate(new Date());
  let editingId = null;
  let events = loadEvents();

  function startOfMonth(date) {
    const value = new Date(date);
    value.setDate(1);
    value.setHours(0, 0, 0, 0);
    return value;
  }

  function formatDate(date) {
    const value = new Date(date);
    const year = value.getFullYear();
    const month = String(value.getMonth() + 1).padStart(2, '0');
    const day = String(value.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
  }

  function formatDisplayDate(dateString) {
    if (!dateString) return '';
    const value = new Date(`${dateString}T00:00:00`);
    return value.toLocaleDateString('es-ES', {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric'
    });
  }

  function formatMonthLabel(date) {
    return `${MONTHS[date.getMonth()]} ${date.getFullYear()}`;
  }

  function loadEvents() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch (error) {
      console.error('No se pudieron cargar los eventos', error);
      return [];
    }
  }

  function saveEvents() {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(events));
  }

  function generateId() {
    if (window.crypto?.randomUUID) {
      return window.crypto.randomUUID();
    }
    return `event_${Date.now()}_${Math.random().toString(16).slice(2)}`;
  }

  function getEventsForDate(dateString) {
    return events
      .filter((event) => event.date === dateString)
      .sort((left, right) => `${left.time}`.localeCompare(`${right.time}`));
  }

  function getEventsForMonth(date) {
    const year = date.getFullYear();
    const month = date.getMonth();
    return events.filter((event) => {
      const eventDate = new Date(`${event.date}T00:00:00`);
      return eventDate.getFullYear() === year && eventDate.getMonth() === month;
    });
  }

  function isToday(dateString) {
    return dateString === formatDate(new Date());
  }

  function clearForm() {
    editingId = null;
    elements.eventId.value = '';
    elements.title.value = '';
    elements.notes.value = '';
    elements.label.value = 'evento';
    elements.date.value = selectedDate;
    elements.time.value = '09:00';
    elements.formTitle.textContent = 'Nuevo evento';
    elements.saveButton.textContent = 'Guardar evento';
    elements.deleteButton.classList.add('hidden');
  }

  function setSelectedDate(dateString) {
    selectedDate = dateString;
    elements.date.value = dateString;
    elements.selectedDateLabel.textContent = formatDisplayDate(dateString);
    elements.dayEventsTitle.textContent = `Eventos del ${formatDisplayDate(dateString)}`;
  }

  function editEvent(eventId) {
    const event = events.find((item) => item.id === eventId);
    if (!event) return;

    editingId = event.id;
    selectedDate = event.date;
    currentMonth = startOfMonth(new Date(`${event.date}T00:00:00`));

    elements.eventId.value = event.id;
    elements.title.value = event.title;
    elements.date.value = event.date;
    elements.time.value = event.time;
    elements.label.value = event.label;
    elements.notes.value = event.notes || '';
    elements.formTitle.textContent = 'Editar evento';
    elements.saveButton.textContent = 'Actualizar evento';
    elements.deleteButton.classList.remove('hidden');

    renderCalendar();
    renderEventsList();
    setSelectedDate(event.date);
  }

  function deleteEvent() {
    if (!editingId) return;
    events = events.filter((event) => event.id !== editingId);
    saveEvents();
    clearForm();
    renderCalendar();
    renderEventsList();
  }

  function submitEvent(event) {
    event.preventDefault();

    const payload = {
      title: elements.title.value.trim(),
      date: elements.date.value,
      time: elements.time.value,
      label: elements.label.value,
      notes: elements.notes.value.trim()
    };

    if (!payload.title || !payload.date || !payload.time || !payload.label) {
      return;
    }

    if (editingId) {
      events = events.map((item) => {
        if (item.id !== editingId) return item;
        return { ...item, ...payload };
      });
    } else {
      events = [
        ...events,
        {
          id: generateId(),
          ...payload
        }
      ];
    }

    selectedDate = payload.date;
    currentMonth = startOfMonth(new Date(`${payload.date}T00:00:00`));
    saveEvents();
    clearForm();
    renderCalendar();
    renderEventsList();
  }

  function renderWeekdays() {
    elements.weekdayRow.innerHTML = WEEKDAYS.map((day) => `<span>${day}</span>`).join('');
  }

  function renderCalendar() {
    elements.monthLabel.textContent = formatMonthLabel(currentMonth);
    const year = currentMonth.getFullYear();
    const month = currentMonth.getMonth();
    const firstDay = new Date(year, month, 1);
    const startOffset = (firstDay.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const previousMonthDays = new Date(year, month, 0).getDate();
    const cells = [];
    const monthlyEvents = getEventsForMonth(currentMonth);

    for (let index = startOffset - 1; index >= 0; index -= 1) {
      const dayNumber = previousMonthDays - index;
      const date = new Date(year, month - 1, dayNumber);
      cells.push(createDayCell(date, true, monthlyEvents));
    }

    for (let day = 1; day <= daysInMonth; day += 1) {
      const date = new Date(year, month, day);
      cells.push(createDayCell(date, false, monthlyEvents));
    }

    const remaining = (7 - (cells.length % 7)) % 7;
    for (let day = 1; day <= remaining; day += 1) {
      const date = new Date(year, month + 1, day);
      cells.push(createDayCell(date, true, monthlyEvents));
    }

    elements.calendarGrid.innerHTML = cells.join('');

    document.querySelectorAll('.day-cell').forEach((cell) => {
      cell.addEventListener('click', () => {
        const dateString = cell.dataset.date;
        setSelectedDate(dateString);
        renderEventsList();
        clearForm();
      });
    });
  }

  function createDayCell(date, outside, monthlyEvents) {
    const dateString = formatDate(date);
    const dayEvents = monthlyEvents
      .filter((event) => event.date === dateString)
      .sort((left, right) => `${left.time}`.localeCompare(`${right.time}`));

    const visibleEvents = dayEvents.slice(0, 3).map((event) => {
      const timeLabel = event.time ? `<small>${event.time}</small>` : '';
      return `<div class="event-chip ${event.label}" title="${escapeHtml(event.title)}">${timeLabel}<span>${escapeHtml(event.title)}</span></div>`;
    }).join('');

    return `
      <button type="button" class="day-cell ${outside ? 'is-outside' : ''} ${dateString === selectedDate ? 'is-selected' : ''} ${isToday(dateString) ? 'is-today' : ''}" data-date="${dateString}">
        <div class="day-head">
          <span class="day-number">${date.getDate()}</span>
          ${dayEvents.length ? `<span class="day-event-count">${dayEvents.length}</span>` : ''}
        </div>
        <div class="day-events">
          ${visibleEvents || '<span class="event-meta">Sin eventos</span>'}
        </div>
      </button>
    `;
  }

  function renderEventsList() {
    const dayEvents = getEventsForDate(selectedDate);
    elements.eventsCounter.textContent = String(dayEvents.length);
    elements.selectedDateLabel.textContent = formatDisplayDate(selectedDate);
    elements.dayEventsTitle.textContent = `Eventos del ${formatDisplayDate(selectedDate)}`;

    if (!dayEvents.length) {
      elements.eventsList.innerHTML = '<div class="event-item"><p class="event-meta">No hay eventos registrados para este día.</p></div>';
      return;
    }

    elements.eventsList.innerHTML = dayEvents.map((event) => `
      <article class="event-item">
        <div class="event-item-header">
          <div>
            <h4>${escapeHtml(event.title)}</h4>
            <p class="event-meta">${event.time} · ${capitalize(event.label)}</p>
          </div>
          <span class="event-chip ${event.label}">${escapeHtml(event.label)}</span>
        </div>
        ${event.notes ? `<p class="event-meta">${escapeHtml(event.notes)}</p>` : ''}
        <div class="event-actions">
          <button type="button" class="mini-button" data-edit-id="${event.id}">Editar</button>
        </div>
      </article>
    `).join('');

    document.querySelectorAll('[data-edit-id]').forEach((button) => {
      button.addEventListener('click', () => editEvent(button.dataset.editId));
    });
  }

  function capitalize(value) {
    return value.charAt(0).toUpperCase() + value.slice(1);
  }

  function escapeHtml(value) {
    return String(value)
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&#39;');
  }

  elements.eventForm.addEventListener('submit', submitEvent);
  elements.clearButton.addEventListener('click', clearForm);
  elements.deleteButton.addEventListener('click', deleteEvent);
  elements.prevMonth.addEventListener('click', () => {
    currentMonth = new Date(currentMonth.getFullYear(), currentMonth.getMonth() - 1, 1);
    renderCalendar();
  });
  elements.nextMonth.addEventListener('click', () => {
    currentMonth = new Date(currentMonth.getFullYear(), currentMonth.getMonth() + 1, 1);
    renderCalendar();
  });
  elements.todayButton.addEventListener('click', () => {
    const today = new Date();
    currentMonth = startOfMonth(today);
    selectedDate = formatDate(today);
    clearForm();
    renderCalendar();
    renderEventsList();
  });

  renderWeekdays();
  setSelectedDate(selectedDate);
  clearForm();
  renderCalendar();
  renderEventsList();
})();