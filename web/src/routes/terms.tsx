import { createFileRoute, Link } from '@tanstack/react-router'

import { Credits } from '../features/players/Credits'
import { MOST_OWED, NOTICE, OPERATOR, STATE } from '../policy'
import { ContactLink, TextPage } from '../ui/TextPage'

export const Route = createFileRoute('/terms')({
  head: () => ({ meta: [{ title: 'Terms of use | Soft Corners' }] }),
  component: Terms,
})

function Terms() {
  return (
    <TextPage title="Terms of use">
      <p>
        Soft Corners is run by {OPERATOR} (“we”). By using the site you agree to these terms. If you do not agree,
        please do not use it.
      </p>

      <h2>Your account</h2>
      <ul>
        <li>
          You must be at least 13 years old. If you are under 18, a parent or guardian must agree to these terms for
          you.
        </li>
        <li>
          Give a working email address and keep your login secure. You are responsible for what happens under your
          account.
        </li>
        <li>
          You can delete your account at any time on the page “<Link to="/account">Your account</Link>”.
        </li>
      </ul>

      <h2>What you add</h2>
      <ul>
        <li>Your inventories, notes, values and photos stay yours.</li>
        <li>
          You let us store, copy and resize them only so that the site can work for you. That permission ends when
          you delete them, apart from our backups. The <Link to="/privacy">privacy policy</Link> says how long those
          last.
        </li>
        <li>Only upload photos that you took or have permission to use.</li>
      </ul>

      <h2>Acceptable use</h2>
      <p>Please do not:</p>
      <ul>
        <li>break the law or infringe anyone’s rights</li>
        <li>upload anything illegal, or any sexual images</li>
        <li>upload malware, or try to get into other accounts or our systems</li>
        <li>overload the site, or use automated tools to copy the catalog or player statistics in bulk</li>
        <li>resell the player statistics shown here</li>
      </ul>
      <p>
        We may remove anything that breaks these rules. We may suspend or close an account that does these things.
        When we reasonably can, we will tell you first and give you time to download your data. If we learn of sexual
        images of children, we close the account at once, report them as the law requires, and keep what the law tells
        us to keep.
      </p>

      <h2>Card details, statistics and values</h2>
      <ul>
        <li>
          We work to keep the catalog correct, but checklists change and contain mistakes. Check a card yourself
          before you buy or sell it.
        </li>
        <li>Values come from estimates you type in and sales you save. They are not appraisals or offers.</li>
        <li>
          Player statistics are for information only. Nothing here is financial or investment advice, and card prices
          can fall.
        </li>
        <li>
          Links to eBay, grading companies and other sites are for convenience. We do not control those sites.
        </li>
      </ul>

      <h2>Names and trademarks</h2>
      <p>
        Card makers, leagues, teams, players and grading companies are named only to identify cards. Soft Corners is
        not affiliated with or endorsed by any of them, or by eBay or NatStat.
      </p>
      <Credits />

      <h2>Copyright complaints</h2>
      <p>
        If something on the site infringes your copyright, email <ContactLink />. Include what the work is, where it
        appears on the site, your contact details, and a statement that you believe in good faith that the use is not
        allowed. We will remove material that infringes, and close the accounts of people who do it repeatedly.
      </p>

      <h2>The software</h2>
      <p>
        The source code is available separately under the MIT license. That license covers the code only. It does not
        cover the catalog, player statistics, prices or anything users add.
      </p>

      <h2>No warranty, and limits on liability</h2>
      <p>
        The site is free and provided “as is”, without warranties of any kind. It may be unavailable or lose data, so
        keep your own export. To the extent the law allows, we are not liable for indirect losses, lost profits, lost
        data, or decisions made using the site. Our total liability is limited to {MOST_OWED}. Some places do not
        allow these limits, so they may not apply to you.
      </p>

      <h2>Changes and law</h2>
      <p>
        We may change these terms and will update the date above. For important changes we will email you at least{' '}
        {NOTICE} days before they apply. The laws of {STATE} govern these terms.
      </p>
      <p>
        Questions: <ContactLink />
      </p>
    </TextPage>
  )
}
