<?php
// Test cases for rules/php.yaml. Run: semgrep --test rules/

// ruleid: own.php.shell-call-with-variable
exec("convert " . $file);
// ruleid: own.php.shell-call-with-variable
$out = shell_exec($command);
// ok: own.php.shell-call-with-variable
exec("ls -la /tmp", $lines);
// ok: own.php.shell-call-with-variable
system(escapeshellcmd($command));

// ruleid: own.php.unserialize-request-input
$a = unserialize($_POST['state']);
// ruleid: own.php.unserialize-request-input
$b = unserialize(base64_decode($_COOKIE['cart']));
// ruleid: own.php.unserialize-request-input
$c = unserialize(file_get_contents("php://input"));
// ok: own.php.unserialize-request-input
$d = unserialize($row['cached']);
// ok: own.php.unserialize-request-input
$e = json_decode($_POST['state'], true);

// ruleid: own.php.osticket-db-query-request-input
db_query("SELECT * FROM ost_ticket WHERE number='" . $_GET['n'] . "'");
// ruleid: own.php.osticket-db-query-request-input
db_query('DELETE FROM ost_x WHERE id=' . $_POST['id']);
// ok: own.php.osticket-db-query-request-input
db_query('SELECT * FROM ost_ticket WHERE number=' . db_input($_GET['n']));
// ok: own.php.osticket-db-query-request-input
db_query('DELETE FROM ost_x WHERE id=' . (int) $_POST['id']);
// ok: own.php.osticket-db-query-request-input
db_query('SELECT 1 FROM ost_x WHERE id=' . intval($_REQUEST['id']));
// ok: own.php.osticket-db-query-request-input
db_query('SELECT COUNT(*) FROM ost_ticket');

// ruleid: own.php.secret-in-log
error_log("login with " . $password);
// ruleid: own.php.secret-in-log
error_log("key: $apiKey");
// ruleid: own.php.secret-in-log
syslog(LOG_INFO, "token " . $access_token);
// ok: own.php.secret-in-log
error_log("login failed for " . $username);
// ok: own.php.secret-in-log
error_log("api key is " . (empty($apiKey) ? "missing" : "set"));

// ruleid: own.php.llm-prompt-with-request-input
$prompt = "Summarise this ticket: " . $_POST['body'];
// ruleid: own.php.llm-prompt-with-request-input
$systemPrompt .= $_GET['hint'];
// ok: own.php.llm-prompt-with-request-input
$prompt = "Summarise the ticket in the <ticket> block.";
// ok: own.php.llm-prompt-with-request-input
$title = "Ticket: " . $_POST['subject'];
// ok: own.php.llm-prompt-with-request-input
$prompt = self::promptText($_POST['prompt'] ?? '');
// ok: own.php.llm-prompt-with-request-input
$prompt = validate_prompt($_POST['prompt']);
// ruleid: own.php.llm-prompt-with-request-input
$prompt = clean("Answer this: " . $_POST['question']);
