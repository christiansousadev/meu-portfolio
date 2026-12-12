"""Browser regression checks for conditional saves on the disposable smoke stack."""

from playwright.sync_api import expect


def check_status(response, expected):
    if response.status != expected:
        error = response.json().get("detail")
        detail = (error[:160] if isinstance(error, str) else "Falha de validação")
        raise AssertionError(f"Configuração retornou {response.status}; esperado {expected}. {detail}")


def exercise_editor(page):
    page.get_by_role("button", name="Apresentação", exact=True).click()
    title = page.get_by_label("Título principal")
    save = page.get_by_title("Salvar alterações (Ctrl + S)")
    pending = page.get_by_text("Alterações pendentes", exact=True)
    synced = page.get_by_text("Sincronizado", exact=True)
    primary = "Título da primeira gravação"
    second = "Título editado durante a gravação"
    other = "Publicação de outra sessão"
    draft = "Rascunho mantido após conflito"

    # Delay resolving the first real response, as on a slow connection.
    page.evaluate("""() => {
      const original = window.fetch;
      window.fetch = async (...args) => {
        const response = await original(...args);
        if (args[0] === '/api/admin/config' && args[1]?.method === 'POST') {
          window.fetch = original;
          await new Promise(resolve => { window.releaseConfigResponse = resolve; });
        }
        return response;
      };
    }""")
    title.fill(primary)
    with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/api/admin/config")) as first, page.expect_request(lambda req: req.method == "POST" and req.url.endswith("/api/admin/config")) as sent:
        save.click()
    assert sent.value.post_data_json["content"]["pt"]["hero"]["greeting"] == primary
    page.wait_for_function("typeof window.releaseConfigResponse === 'function'")
    check_status(first.value, 200)
    assert not sent.value.headers.get("if-match", "").startswith("W/"), "O proxy enfraqueceu o ETag usado para edição"
    title.fill(second)
    page.evaluate("window.releaseConfigResponse()")
    expect(save).to_be_enabled()
    expect(pending).to_be_visible()
    expect(title).to_have_value(second)
    with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/api/admin/config")) as response:
        save.click()
    check_status(response.value, 200)
    expect(synced).to_be_visible()

    # A second writer publishes a newer version through the same API.
    status = page.evaluate("""async (greeting) => {
      const get = await fetch('/api/admin/config?filename=portfolio.json');
      const content = await get.json();
      content.pt.hero.greeting = greeting;
      const update = await fetch('/api/admin/config', {
        method: 'POST', headers: {'Content-Type':'application/json','If-Match':get.headers.get('ETag')},
        body: JSON.stringify({filename:'portfolio.json',content})
      });
      return update.status;
    }""", other)
    assert status == 200, f"A segunda sessão recebeu HTTP {status}"
    title.fill(draft)
    with page.expect_response(lambda res: res.request.method == "POST" and res.url.endswith("/api/admin/config")) as stale:
        save.click()
    check_status(stale.value, 412)
    expect(pending).to_be_visible()
    expect(title).to_have_value(draft)
    expect(page.get_by_text("Outra sessão publicou", exact=False)).to_be_visible()
    published = page.evaluate("""async () => (await (await fetch('/api/portfolio')).json()).pt.hero.greeting""")
    assert published == other
