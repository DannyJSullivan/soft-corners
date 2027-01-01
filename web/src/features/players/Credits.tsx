import './players.css'

/** Both sources ask for these exact sentences. Retrosheet’s has to be easy to see, so neither is in small print. */
export function Credits() {
  return (
    <footer className="credits">
      <p>
        The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested
        parties may contact Retrosheet at "<a href="https://www.retrosheet.org">www.retrosheet.org</a>".
      </p>
      <p>
        Contains information from <a href="https://github.com/chadwickbureau/register">Chadwick register</a> which
        is made available under the{' '}
        <a href="https://opendatacommons.org/licenses/by/1-0/">ODC Attribution License</a>.
      </p>
    </footer>
  )
}
