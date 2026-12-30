import org.zendesk.client.v2.Zendesk;

public class TicketSync {
    public static void main(String[] args) {
        Zendesk zd = new Zendesk.Builder("https://acme.zendesk.com")
                .setUsername(System.getenv("ZENDESK_EMAIL"))
                .setToken(System.getenv("ZENDESK_API_TOKEN"))
                .build();
        zd.getTickets().forEach(t -> System.out.println(t.getSubject()));
        zd.close();
    }
}
