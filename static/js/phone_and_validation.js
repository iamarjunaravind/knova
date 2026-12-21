(function () {
  const COUNTRY_CODES = [
    { code: '+973', label: 'BH +973' },
    { code: '+971', label: 'AE +971' },
    { code: '+966', label: 'SA +966' },
    { code: '+974', label: 'QA +974' },
    { code: '+965', label: 'KW +965' },
    { code: '+968', label: 'OM +968' },
    { code: '+91', label: 'IN +91' },
    { code: '+92', label: 'PK +92' },
    { code: '+44', label: 'UK +44' },
    { code: '+1', label: 'US +1' },
    { code: '+61', label: 'AU +61' },
    { code: '+49', label: 'DE +49' },
    { code: '+33', label: 'FR +33' },
    { code: '+353', label: 'IE +353' },
    { code: '+60', label: 'MY +60' },
    { code: '+65', label: 'SG +65' },
    { code: '+20', label: 'EG +20' },
    { code: '+962', label: 'JO +962' },
    { code: '+961', label: 'LB +961' },
    { code: '+63', label: 'PH +63' },
    { code: '+880', label: 'BD +880' },
    { code: '+94', label: 'LK +94' },
    { code: '+977', label: 'NP +977' }
  ];

  // Sort longest code first for prefix matching
  const SORTED_CODES = COUNTRY_CODES.slice().sort((a, b) => b.code.length - a.code.length);

  function parseExistingPhone(rawVal) {
    const val = (rawVal || '').trim();
    if (!val) return { code: '+973', local: '' };
    if (val.startsWith('+')) {
      for (const item of SORTED_CODES) {
        if (val.startsWith(item.code)) {
          return { code: item.code, local: val.slice(item.code.length).trim() };
        }
      }
      const m = val.match(/^(\+\d{1,4})\s*(.*)$/);
      if (m) return { code: m[1], local: (m[2] || '').trim() };
    }
    return { code: '+973', local: val };
  }

  function ensurePhoneStyles() {
    if (document.getElementById('knovaPhoneStyles')) return;
    const style = document.createElement('style');
    style.id = 'knovaPhoneStyles';
    style.textContent = [
      '.knova-phone-wrap { display:flex !important; align-items:stretch !important; gap:8px !important; width:100% !important; }',
      '.input-icon-wrap .knova-phone-wrap select.knova-cc-select, .knova-phone-wrap select.knova-cc-select {',
      '  flex:0 0 auto !important; width:112px !important; min-width:112px !important; max-width:112px !important;',
      '  min-height:40px !important; padding:8px 24px 8px 10px !important; background-position:right 8px center !important;',
      '  text-align:left !important; border:1.5px solid #cbd5e1 !important; border-radius:10px !important;',
      '  background-color:#f8fafc !important; color:#0f172a !important; font-size:13px !important; font-weight:650 !important;',
      '  cursor:pointer !important; box-sizing:border-box !important;',
      '}',
      '.input-icon-wrap .knova-phone-wrap input, .knova-phone-wrap input {',
      '  flex:1 1 auto !important; min-width:0 !important; padding-left:12px !important;',
      '}'
    ].join('\n');
    document.head.appendChild(style);
  }

  function enhancePhoneInput(input) {
    if (!input || input.dataset.ccEnhanced === '1') return;
    if (input.type === 'hidden') return;
    input.dataset.ccEnhanced = '1';
    ensurePhoneStyles();

    const parsed = parseExistingPhone(input.value);

    // Hide left icon inside .input-icon-wrap if present so it doesn't overlap the country select
    const iconWrap = input.closest('.input-icon-wrap');
    if (iconWrap) {
      const leftIcon = iconWrap.querySelector('.input-icon');
      if (leftIcon) leftIcon.style.display = 'none';
      input.style.paddingLeft = '12px';
    }

    const wrapper = document.createElement('div');
    wrapper.className = 'knova-phone-wrap';

    const select = document.createElement('select');
    select.className = 'knova-cc-select';
    select.setAttribute('aria-label', 'Country Code');

    let hasCode = false;
    COUNTRY_CODES.forEach(item => {
      const opt = document.createElement('option');
      opt.value = item.code;
      opt.textContent = item.label;
      if (item.code === parsed.code) {
        opt.selected = true;
        hasCode = true;
      }
      select.appendChild(opt);
    });
    if (!hasCode && parsed.code) {
      const opt = document.createElement('option');
      opt.value = parsed.code;
      opt.textContent = parsed.code;
      opt.selected = true;
      select.appendChild(opt);
    }

    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(select);
    wrapper.appendChild(input);

    input.style.flex = '1 1 auto';
    input.style.minWidth = '0';
    input.value = parsed.local;
    if (!input.placeholder || input.placeholder.startsWith('+')) {
      input.placeholder = '50 123 4567';
    }

    function validatePhoneField() {
      const raw = (input.value || '').trim();
      if (!raw) {
        if (input.required) {
          input.setCustomValidity('Please enter your mobile number.');
        } else {
          input.setCustomValidity('');
        }
        return !input.required;
      }
      // If user typed a full +code inside input, strip it into select if matched
      if (raw.startsWith('+')) {
        const reparsed = parseExistingPhone(raw);
        for (const opt of select.options) {
          if (opt.value === reparsed.code) {
            select.value = reparsed.code;
            input.value = reparsed.local;
            break;
          }
        }
      }
      const digitsOnly = (input.value || '').replace(/\D/g, '');
      const codeDigits = (select.value || '').replace(/\D/g, '');
      const totalDigits = codeDigits.length + digitsOnly.length;

      if (!/^[\d\s\-()]+$/.test((input.value || '').trim())) {
        input.setCustomValidity('Mobile number must contain digits only.');
        return false;
      }
      if (digitsOnly.length < 6 || digitsOnly.length > 13 || totalDigits < 8 || totalDigits > 15) {
        input.setCustomValidity('Enter a valid mobile number (6 to 13 digits after country code).');
        return false;
      }
      input.setCustomValidity('');
      return true;
    }

    input._getCombinedPhone = function () {
      const raw = (input.value || '').trim();
      if (!raw) return '';
      if (raw.startsWith('+')) return raw;
      const digits = raw.replace(/\D/g, '');
      return digits ? (select.value + ' ' + digits) : '';
    };

    input.addEventListener('input', validatePhoneField);
    select.addEventListener('change', validatePhoneField);

    const form = input.closest('form');
    if (form && !form.dataset.knovaPhoneBound) {
      form.dataset.knovaPhoneBound = '1';
      form.addEventListener('submit', function (e) {
        const phoneInputs = form.querySelectorAll('input[data-cc-enhanced="1"]');
        for (const pi of phoneInputs) {
          const val = (pi.value || '').trim();
          if (val || pi.required) {
            const digitsOnly = val.replace(/\D/g, '');
            const codeSelect = pi.parentNode.querySelector('.knova-cc-select');
            const codeDigits = codeSelect ? codeSelect.value.replace(/\D/g, '') : '';
            const totalDigits = codeDigits.length + digitsOnly.length;
            if (!val && pi.required) {
              pi.setCustomValidity('Please enter your mobile number.');
              pi.reportValidity();
              e.preventDefault();
              return false;
            }
            if (val && (!/^[\d\s\-()]+$/.test(val) || digitsOnly.length < 6 || digitsOnly.length > 13 || totalDigits < 8 || totalDigits > 15)) {
              pi.setCustomValidity('Enter a valid mobile number with country code (6 to 13 digits).');
              pi.reportValidity();
              e.preventDefault();
              return false;
            }
            pi.setCustomValidity('');
          }
        }
        // Combine into <code digits> right before native submit
        for (const pi of phoneInputs) {
          if (typeof pi._getCombinedPhone === 'function') {
            const combined = pi._getCombinedPhone();
            if (combined) pi.value = combined;
          }
        }
      });
    }
  }

  function enhanceGeneralFieldValidation(form) {
    if (!form || form.dataset.knovaValBound === '1') return;
    form.dataset.knovaValBound = '1';

    // Email format validation
    form.querySelectorAll('input[type="email"]').forEach(el => {
      el.addEventListener('input', function () {
        const v = (el.value || '').trim();
        if (v && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v)) {
          el.setCustomValidity('Please enter a valid email address.');
        } else {
          el.setCustomValidity('');
        }
      });
    });

    // Name fields validation (no digits, min 2 chars when filled/required)
    form.querySelectorAll('input[name="full_name"], input[name="first_name"], input[name="last_name"], input[name="student_first_name"], input[name="student_last_name"]').forEach(el => {
      el.addEventListener('input', function () {
        const v = (el.value || '').trim();
        if (!v) {
          el.setCustomValidity('');
          return;
        }
        if (v.length < 2) {
          el.setCustomValidity('Name must be at least 2 characters.');
        } else if (/\d/.test(v)) {
          el.setCustomValidity('Name cannot contain numbers.');
        } else {
          el.setCustomValidity('');
        }
      });
    });

    // Date of birth cannot be in the future
    form.querySelectorAll('input[name="date_of_birth"][type="date"]').forEach(el => {
      const today = new Date().toISOString().split('T')[0];
      if (!el.getAttribute('max')) el.setAttribute('max', today);
      el.addEventListener('change', function () {
        if (el.value && el.value > today) {
          el.setCustomValidity('Date of birth cannot be in the future.');
        } else {
          el.setCustomValidity('');
        }
      });
    });
  }

  window.getFormattedPhone = function (el) {
    if (!el) return '';
    if (typeof el._getCombinedPhone === 'function') {
      return el._getCombinedPhone();
    }
    return (el.value || '').trim();
  };

  function initAll() {
    if (window.location.pathname.indexOf('/dashboard/cms') === 0) {
      document.querySelectorAll('form').forEach(enhanceGeneralFieldValidation);
      return;
    }
    document.querySelectorAll('input[type="tel"], input[name="phone"], input[name="mobile"], input[name="student_mobile"], input[name="whatsapp_number"], input[name="pp_mobile"]').forEach(enhancePhoneInput);
    document.querySelectorAll('form').forEach(enhanceGeneralFieldValidation);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initAll);
  } else {
    initAll();
  }
})();
