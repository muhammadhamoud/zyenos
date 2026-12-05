/* Alpine components for the property pickers (templates/widgets/property_*.html). */

// Several properties: checkboxes with search, select-all/shown, clear, selected-only and a count.
window.multiPicker = function () {
  return {
    q: '',
    onlySelected: false,
    total: 0,
    selected: 0,
    shown: 0,
    init() {
      this.count();
      this.$watch('q', () => this.$nextTick(() => this.countShown()));
      this.$watch('onlySelected', () => this.$nextTick(() => this.countShown()));
    },
    boxes() { return Array.from(this.$refs.list.querySelectorAll('input[type=checkbox]')); },
    matches(label, box) {
      const words = this.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
      if (this.onlySelected && !box.checked) return false;
      return words.every(w => label.includes(w));
    },
    visible(el) {
      // Read q/onlySelected so Alpine re-evaluates x-show when they change.
      void this.q; void this.onlySelected; void this.selected;
      return this.matches(el.dataset.label || '', el.querySelector('input'));
    },
    shownBoxes() { return this.boxes().filter(b => this.matches(b.closest('label').dataset.label || '', b)); },
    count() {
      const boxes = this.boxes();
      this.total = boxes.length;
      this.selected = boxes.filter(b => b.checked).length;
      this.countShown();
    },
    countShown() { this.shown = this.shownBoxes().length; },
    setBoxes(list, on) {
      list.forEach(b => { if (b.checked !== on) { b.checked = on; b.dispatchEvent(new Event('change', { bubbles: true })); } });
      this.count();
    },
    selectShown() { this.setBoxes(this.shownBoxes(), true); },
    clearShown() { this.setBoxes(this.q || this.onlySelected ? this.shownBoxes() : this.boxes(), false); },
  };
};

// One property: searchable list over a hidden native <select> (keeps id, name, required, change events).
window.selectPicker = function () {
  return {
    open: false,
    q: '',
    active: 0,
    value: '',
    label: '',
    disabled: false,
    options: [],
    // Declared here so it stays on this picker: Alpine writes an undeclared property to the
    // outermost x-data (the layout), where the next picker on the page would overwrite it.
    select: null,
    init() {
      this.select = this.$root.querySelector('select');
      this.read();
      // Page scripts may refill the options (dependent dropdowns): stay in sync.
      new MutationObserver(() => this.read()).observe(this.select, { childList: true, subtree: true });
      this.select.addEventListener('change', () => this.read());
      // Typing narrows the list: highlight its first match so Enter picks what is shown.
      this.$watch('q', () => { this.active = 0; });
    },
    read() {
      // An option may carry a short code (data-code, e.g. a property's resort code): shown beside the
      // name and searchable too.
      this.options = Array.from(this.select.options).map(o => {
        const code = o.dataset.code || '';
        return { value: o.value, label: o.textContent.trim(), code, search: (o.textContent + ' ' + code).toLowerCase() };
      });
      this.value = this.select.value;
      this.disabled = this.select.disabled;
      const current = this.options.find(o => o.value === this.value);
      this.label = current ? current.label : (this.options[0] ? this.options[0].label : '');
    },
    get filtered() {
      const words = this.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
      return this.options.filter(o => words.every(w => o.search.includes(w)));
    },
    toggle(force) {
      if (this.disabled) { this.open = false; return; }
      this.open = force === undefined ? !this.open : force;
      if (this.open) {
        this.q = '';
        this.active = Math.max(0, this.filtered.findIndex(o => o.value === this.value));
        this.$nextTick(() => { this.$refs.search.focus(); this.scrollActive(); });
      }
    },
    move(step) {
      const n = this.filtered.length;
      if (!n) return;
      this.active = (this.active + step + n) % n;
      this.$nextTick(() => this.scrollActive());
    },
    scrollActive() {
      const el = this.$root.querySelectorAll('.picker-select-option')[this.active];
      if (el) el.scrollIntoView({ block: 'nearest' });
    },
    chooseActive() { const opt = this.filtered[this.active]; if (opt) this.choose(opt); },
    choose(opt) {
      this.open = false;
      if (this.select.value !== opt.value) {
        this.select.value = opt.value;
        this.select.dispatchEvent(new Event('change', { bubbles: true }));
      }
      this.read();
      this.$refs.button.focus();
    },
  };
};
