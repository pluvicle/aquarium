const form = document.querySelector('[data-account]');
const isRegistration = form.dataset.account === 'register';
const errorMessage = form.querySelector('[data-account-error]');
const submitButton = form.querySelector('button[type="submit"]');
const next = new URLSearchParams(location.search).get('next');
const destinations = { booking: '/booking/', reservations: '/my-reservations/', species: '/species-management/' };
const destination = Object.hasOwn(destinations, next) ? destinations[next] : destinations.reservations;
const alternate = document.querySelector(isRegistration ? '.register-link a' : '.login-link a');
if (Object.hasOwn(destinations, next)) {
    alternate.href += '?next=' + next;
}

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (submitButton.disabled) return;

    errorMessage.textContent = '';
    const data = new FormData(form);
    const username = data.get('username').trim();
    const password = data.get('password');
    if (!/^[a-zA-Z0-9_-]{3,30}$/.test(username)) {
        errorMessage.textContent = '用户名须为 3 至 30 位字母、数字、下划线或短横线';
        return;
    }
    if (isRegistration && password !== data.get('confirm-password')) {
        errorMessage.textContent = '两次输入的密码不一致';
        return;
    }

    submitButton.disabled = true;
    try {
        const response = await fetch('/api/account/' + form.dataset.account, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password }),
        });
        if (response.ok) {
            location.replace(destination);
            return;
        }
        const { detail } = await response.json();
        errorMessage.textContent = typeof detail === 'string' ? detail : '请检查用户名和密码格式';
    } catch {
        errorMessage.textContent = '暂时无法连接账户服务，请稍后重试';
    } finally {
        submitButton.disabled = false;
    }
});
