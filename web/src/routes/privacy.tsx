import { createFileRoute, Link } from '@tanstack/react-router'

import { BACKUPS, EMAILS, LOGS, OPERATOR, REPLY, UNCONFIRMED } from '../policy'
import { ContactLink, TextPage } from '../ui/TextPage'

export const Route = createFileRoute('/privacy')({
  head: () => ({ meta: [{ title: 'Privacy policy | Soft Corners' }] }),
  component: Privacy,
})

const COLLECTED = [
  [
    'Username, email address, password, and when you joined and last signed in',
    'To sign you in and send important notices. We store the password in a form we cannot read.',
  ],
  [
    'Inventories, card details, prices, notes and photos you add',
    'To show them to you and work out your totals',
  ],
  [
    'Your settings, such as the theme and the columns you picked',
    'To show the site the way you chose',
  ],
  [
    'Technical logs, such as IP address, browser and pages requested',
    'To keep the site secure and fix problems',
  ],
]

function Privacy() {
  return (
    <TextPage title="Privacy policy">
      <p>
        We collect what the site needs to work, and we do not sell it. Soft Corners is run by {OPERATOR}.
      </p>

      <h2>What we collect</h2>
      <div className="table">
        <table>
          <thead>
            <tr>
              <th scope="col">Information</th>
              <th scope="col">Why</th>
            </tr>
          </thead>
          <tbody>
            {COLLECTED.map(([what, why]) => (
              <tr key={what}>
                <td>{what}</td>
                <td>{why}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        Location data is removed from photos before they are saved. We do not ask for your birth date, address or
        payment details.
      </p>

      <h2>Who can see it</h2>
      <p>
        Your inventories, values and photos are private to your account. We look at them only to fix a problem you
        report, to protect the site, or when the law requires it.
      </p>
      <p>These companies process data for us:</p>
      <ul>
        <li>Vercel, which delivers the site and passes requests to our server</li>
        <li>Neon, which hosts our database</li>
        <li>Cloudflare, which stores photos and encrypted backups</li>
        <li>SMTP2GO, which sends our emails</li>
        <li>Tailscale, which carries encrypted traffic to our server and cannot read it</li>
      </ul>
      <p>We run the server that handles your requests ourselves. It also keeps encrypted backups.</p>
      <p>
        We do not sell or rent personal information or share it for advertising. We do not send information about you
        to NatStat or eBay. A link to eBay contains the name of the card, and a link to a grading company can contain
        the number on the slab. When you follow a link, the other site’s own privacy policy applies.
      </p>

      <h2>Cookies and tracking</h2>
      <p>
        We use two cookies. <code>sessionid</code> keeps you signed in, and <code>csrftoken</code> stops other sites
        from sending forms in your name. Your browser also remembers your theme, and how far you scrolled on each page
        until you close the tab. We do not use advertising or analytics trackers, and we do not let other companies
        track you on this site. Because we do not track you across other sites, we do not respond differently to “Do
        Not Track” signals.
      </p>

      <h2>How long we keep it</h2>
      <ul>
        <li>
          Account and inventory data: until you delete it or your account. If we close your account, we keep its data
          until you ask us to delete it. If you never confirm your email address and never sign in, we delete the
          account after {UNCONFIRMED} days. We keep something longer only when the law requires it.
        </li>
        <li>
          Backups: up to {BACKUPS} days after that. If our backups stop working, we keep the last copies until they
          work again.
        </li>
        <li>
          Our technical logs: up to {LOGS} days. The companies above keep logs of their own, for as long as their
          policies say.
        </li>
        <li>
          Counts of tries, such as sign-ins from one IP address: up to a day. We use them to stop abuse.
        </li>
        <li>
          Emails we send you: SMTP2GO keeps details such as your address, the subject and the time for {EMAILS} days,
          and a full copy of about one in a thousand emails.
        </li>
        <li>
          After an account is deleted: its number and the time it was made, for about {BACKUPS} days. With those we can
          delete it again if we ever have to restore a backup.
        </li>
      </ul>

      <h2>Your choices</h2>
      <p>
        Wherever you live, you can view, change and delete your cards and photos on the site. On the page “
        <Link to="/account">Your account</Link>” you can change your email address and your password, download everything we
        have about you, and delete your account. If you forget your password, you can reset it from the{' '}
        <Link to="/sign-in">sign-in page</Link>. To change your username, or if you still cannot sign in, email{' '}
        <ContactLink />. We will reply within {REPLY} days.
      </p>

      <h2>Children</h2>
      <p>
        The site is not for children under 13. If we learn that a child under 13 has given us personal information, we
        will delete it. Parents can contact us at the address above.
      </p>

      <h2>Security</h2>
      <p>
        We use encrypted connections and limit who can reach the data. No site is perfectly secure. If a breach
        affects your information, we will notify you as the law requires.
      </p>

      <h2>Where data is kept, and changes</h2>
      <p>
        Our server and database are in the United States. Cloudflare stores photos and backups in its Eastern North
        America region, which may include places outside the United States. SMTP2GO handles our emails in the United
        States. If this policy changes, we will update the
        date above and email you about important changes before they apply.
      </p>
    </TextPage>
  )
}
