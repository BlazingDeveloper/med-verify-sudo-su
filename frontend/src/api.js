// The Vite server passes these requests on to the backend (see vite.config.js).
async function request(method, path, body) {
    let response;
    try {
        response = await fetch(path, {
            method,
            headers: body ? { 'Content-Type': 'application/json' } : {},
            body: body && JSON.stringify(body),
        });
    } catch {
        throw new Error("Can't reach the server. Is the backend running?");
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const message = data?.error ?? (response.status >= 500 ? "Can't reach the server. Is the backend running?" : 'Something went wrong.');
        throw Object.assign(new Error(message), { status: response.status });
    }
    return data;
}

export const get = (path) => request('GET', path);
export const post = (path, body) => request('POST', path, body);
