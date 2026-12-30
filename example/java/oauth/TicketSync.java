import org.zendesk.client.v2.Zendesk;

public class TicketSync {
    public static void main(String[] args) {
        Zendesk zd = new Zendesk.Builder("https://acme.zendesk.com")
                .setOauthToken(System.getenv("ZENDESK_OAUTH_ACCESS_TOKEN"))
                .build();
        zd.getTickets().forEach(t -> System.out.println(t.getSubject()));
        zd.close();
    }
}
