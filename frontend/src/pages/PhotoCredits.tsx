import credits from '../constants/photoCredits.json'

/** Sources of the product photos. The CC BY-SA photo needs its author, licence and changes shown on the site. */
export function PhotoCredits() {
  return (
    <section className="panel wrap">
      <h1>Nguồn ảnh sản phẩm</h1>
      <p className="muted">Ảnh chỉ để minh họa loại sản phẩm, không phải ảnh chụp hàng thật. Mọi ảnh đều đã được cắt vuông.</p>
      <div className="table-wrap">
        <table className="data">
          <thead>
            <tr><th>Sản phẩm</th><th>Nguồn</th><th>Giấy phép</th><th>Ghi chú</th></tr>
          </thead>
          <tbody>
            {credits.map((c) => (
              <tr key={c.key}>
                <td>{c.name}</td>
                <td><a href={c.page} target="_blank" rel="noreferrer">{c.author ?? 'Pexels'}</a></td>
                <td><a href={c.licence_url} target="_blank" rel="noreferrer">{c.licence}</a></td>
                <td>{[c.changes, c.note].filter(Boolean).join('. ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
